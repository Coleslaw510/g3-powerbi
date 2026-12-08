"""Power Query (M) definitions for the G3 semantic model.

Every entry is a plain M expression. `emit_tmdl` prefixes each line with the
indentation TMDL requires for a partition `source` block.

Design notes
------------
* One folder in, five reports out. `RawSheets` opens every workbook in
  ``SourceFolder``, exposes every worksheet and tags each one with the report
  type its header row looks like. Nothing depends on a file or sheet name, so
  a renamed export still lands in the right table.
* `fnPick` is the column-alias resolver: it normalises a header to
  letters+digits and returns the first candidate that matches, which is how
  "Total Expenditure", "commitment_amt_cum" and "Commitments Cum" all become
  the commitment column.
* Missing columns and missing files degrade to empty tables rather than a
  refresh error, matching the HTML dashboard's behaviour.
"""

# --------------------------------------------------------------------------
# Helper functions (shared M expressions)
# --------------------------------------------------------------------------

# Default for the SourceFolder parameter. Point the parameter at a SharePoint
# library or a network share in Power BI Desktop; nothing else needs editing.
SOURCE_FOLDER = "C:/G3/Source"

HELPERS = {}

HELPERS["fnToken"] = r"""// Header token: lower case, letters and digits only. "Total Expenditure" -> "totalexpenditure".
(v as any) as text =>
    let
        s = if v = null then "" else Text.From(v),
        noNbsp = Text.Replace(s, Character.FromNumber(160), " "),
        low = Text.Lower(noNbsp),
        tok = Text.Select(low, {"a" .. "z", "0" .. "9"})
    in
        tok"""

HELPERS["fnAmount"] = r"""// Reads a number from anything Excel hands over, including "($1,234.56)", "1,234.56-" and "$-12.00".
(v as any) as nullable number =>
    if v = null then
        null
    else if Value.Is(v, type number) then
        v
    else
        let
            raw = Text.Trim(Text.From(v)),
            blank = raw = "" or Text.Upper(raw) = "NULL" or Text.Upper(raw) = "N/A" or raw = "-",
            paren = Text.StartsWith(raw, "(") and Text.EndsWith(raw, ")"),
            s1 = if paren then Text.Middle(raw, 1, Text.Length(raw) - 2) else raw,
            t1 = Text.Trim(s1),
            trail = Text.EndsWith(t1, "-"),
            s2 = if trail then Text.Trim(Text.Start(t1, Text.Length(t1) - 1)) else t1,
            lead = Text.StartsWith(s2, "-") or Text.StartsWith(s2, Character.FromNumber(8722)),
            s3 = if lead then Text.Trim(Text.Middle(s2, 1)) else s2,
            digits = Text.Select(s3, {"0" .. "9", ".", ",", "e", "E"}),
            plain = Text.Replace(digits, ",", ""),
            n = try Number.FromText(plain, "en-US") otherwise null,
            flips = (if paren then 1 else 0) + (if trail then 1 else 0) + (if lead then 1 else 0)
        in
            if blank or n = null then
                null
            else if Number.Mod(flips, 2) = 1 then
                -n
            else
                n"""

HELPERS["fnFiscalMonth"] = r"""// Fiscal month 1..12 (October = 1). Accepts 2, "P02", "2027002", "October", a date.
(v as any) as nullable number =>
    if v = null then
        null
    else if Value.Is(v, type number) then
        let
            n = Number.Round(v)
        in
            if n >= 2000001 and n <= 2099012 then
                (if Number.Mod(n, 1000) >= 1 and Number.Mod(n, 1000) <= 12 then Number.Mod(n, 1000) else null)
            else if n >= 1 and n <= 12 then
                n
            else
                null
    else
        let
            t = Text.Lower(Text.Trim(Text.From(v))),
            names = {{"oct", 1}, {"nov", 2}, {"dec", 3}, {"jan", 4}, {"feb", 5}, {"mar", 6}, {"apr", 7}, {"may", 8}, {"jun", 9}, {"jul", 10}, {"aug", 11}, {"sep", 12}},
            byName = List.First(List.Select(names, each Text.StartsWith(t, _{0})), null),
            digits = Text.Select(t, {"0" .. "9"}),
            num = if digits = "" then null else try Number.FromText(digits) otherwise null,
            n2 = if num = null then null else if num >= 2000001 and num <= 2099012 then Number.Mod(num, 1000) else num
        in
            if byName <> null then
                byName{1}
            else if n2 <> null and n2 >= 1 and n2 <= 12 then
                n2
            else
                null"""

HELPERS["fnFiscalYear"] = r"""// Fiscal year as 4 characters of text: 2027, "FY27", "2027.0" -> "2027".
(v as any) as nullable text =>
    if v = null then
        null
    else
        let
            digits = Text.Select(Text.From(v), {"0" .. "9"}),
            n = if digits = "" then null else try Number.FromText(digits) otherwise null
        in
            if n = null then
                null
            else if n < 100 then
                Text.From(2000 + n)
            else
                Text.From(Number.Round(n))"""

HELPERS["fnNormFA"] = r"""// Functional Area join key: letters and digits, upper case, leading zeros dropped when all digits.
(v as any) as text =>
    let
        s = Text.Upper(Text.Select(Text.From(if v = null then "" else v), {"A" .. "Z", "0" .. "9"})),
        allDigits = s <> "" and Text.Length(Text.Select(s, {"0" .. "9"})) = Text.Length(s),
        trimmed = if allDigits then Text.TrimStart(s, "0") else s
    in
        if trimmed = "" then (if s = "" then "" else "0") else trimmed"""

HELPERS["fnNormAcct"] = r"""// Account join key: case, padding, hidden characters and spacing around / - & are ignored.
(v as any) as text =>
    let
        s = if v = null then "" else Text.From(v),
        cleaned = Text.Replace(Text.Replace(Text.Replace(s, Character.FromNumber(160), " "), Character.FromNumber(8203), ""), "#(tab)", " "),
        parts = List.Select(List.Transform(Text.Split(cleaned, " "), each Text.Trim(_)), each _ <> ""),
        joined = Text.Combine(parts, " ")
    in
        Text.Upper(joined)"""

HELPERS["fnNormDoc"] = r"""// Document number join key: letters and digits, upper case.
(v as any) as text =>
    Text.Upper(Text.Select(Text.From(if v = null then "" else v), {"A" .. "Z", "0" .. "9"}))"""

HELPERS["fnUnitKey"] = r"""// UIC key: letters and digits, upper case.
(v as any) as text =>
    Text.Upper(Text.Select(Text.From(if v = null then "" else v), {"A" .. "Z", "0" .. "9"}))"""

HELPERS["fnHeaderRow"] = r"""// Zero-based index of the header row: the first row that is all text and has at
// least three labels. Real GFEBS exports often carry a title row or two above it.
(tbl as table) as number =>
    let
        Rows = Table.ToRows(Table.FirstN(tbl, 20)),
        Count = List.Count(Rows),
        Idx = if Count = 0 then {} else {0 .. Count - 1},
        TextScore = List.Transform(Idx, (i) => List.Count(List.Select(Rows{i}, each Value.Is(_, type text) and Text.Trim(Text.From(_)) <> ""))),
        NumScore = List.Transform(Idx, (i) => List.Count(List.Select(Rows{i}, each Value.Is(_, type number)))),
        Good = List.Select(Idx, (i) => TextScore{i} >= 3 and NumScore{i} = 0)
    in
        if List.IsEmpty(Good) then 0 else List.First(Good)"""

HELPERS["fnSheetKind"] = r"""// Which report is this worksheet? Decided by its header row, never by its name.
(tbl as table, hr as number) as nullable text =>
    let
        AllRows = Table.ToRows(tbl),
        Row = if List.Count(AllRows) > hr then AllRows{hr} else {},
        Names = List.Transform(Row, each fnToken(_)),
        Has = (x as text) as logical => List.Contains(Names, x),
        MonthCount = List.Count(List.Distinct(List.RemoveNulls(List.Transform(Row, each fnFiscalMonth(_)))))
    in
        if Has("earmarkedfunds") and (Has("amountopentc") or Has("amountopen")) then
            "fmz3"
        else if Has("entrytype") and Has("amount") and (Has("internalorder") or Has("dpc")) then
            "commit"
        else if Has("contractdocno") or Has("obligationamtcum") or Has("commitmentamtcum") or Has("disbursementamtcum") then
            "export"
        else if (Has("prioritization") or Has("priority")) and MonthCount >= 6 then
            "plan"
        else if (Has("account") or Has("acct") or Has("accountname")) and MonthCount >= 6 and not (Has("tdp") or Has("afp")) then
            "plan"
        else if (Has("prioritization") or Has("priority")) and (Has("account") or Has("acct") or Has("accountname")) then
            "spkey"
        else if (Has("commitmentitem") or Has("commititem")) and (Has("description") or Has("desc")) and not (Has("dpc") or Has("internalorder") or Has("tdc")) and not (Has("account") or Has("acct")) then
            "cikey"
        else if Has("uic") and (Has("unitname") or Has("unit") or (Has("name") and (Has("msc") or Has("battalionunit")))) then
            "unitkey"
        else if Has("hierarchylevel") or (Has("level") and (Has("parentuic") or Has("parent") or Has("order"))) then
            "hierkey"
        else if Has("tdc") or ((Has("dpc") or Has("internalorder")) and (Has("description") or Has("desc"))) then
            "dpckey"
        else if (Has("tdp") or Has("afp")) and (Has("account") or Has("acct") or Has("accountname")) then
            "fundkey"
        else if Has("functionalarea") and (Has("account") or Has("acct") or Has("accountname")) then
            "acctkey"
        else
            null"""

HELPERS["fnPromote"] = r"""// Promote the detected header row into column names.
(tbl as table, hr as number) as table =>
    Table.PromoteHeaders(Table.Skip(tbl, hr), [PromoteAllScalars = true])"""

HELPERS["fnPick"] = r"""// Resolve a logical column from a list of candidate header tokens.
// Returns a list the same length as the table, or nulls when nothing matches.
(tbl as table, candidates as list) as list =>
    let
        Names = Table.ColumnNames(tbl),
        Tokens = List.Transform(Names, each fnToken(_)),
        Found = List.First(List.Select(candidates, (c) => List.Contains(Tokens, c)), null),
        Idx = if Found = null then null else List.PositionOf(Tokens, Found)
    in
        if Idx = null then List.Repeat({null}, Table.RowCount(tbl)) else Table.Column(tbl, Names{Idx})"""

HELPERS["fnSheet"] = r"""// The newest worksheet whose header row looks like the requested report, or null.
(kind as text) as nullable record =>
    let
        Matches = Table.Sort(Table.SelectRows(RawSheets, each [Kind] = kind), {{"Modified", Order.Descending}}),
        Result =
            if Table.IsEmpty(Matches) then
                null
            else
                [Data = Matches{0}[Data], HeaderRow = Matches{0}[HeaderRow], File = Matches{0}[FileName], Sheet = Matches{0}[SheetName]]
    in
        Result"""

HELPERS["fnTable"] = r"""// The promoted table for a report type, or a one-column stub so downstream steps still run.
(kind as text) as table =>
    let
        S = fnSheet(kind),
        Result = if S = null then #table({"Empty"}, {}) else fnPromote(S[Data], S[HeaderRow])
    in
        Result"""


# --------------------------------------------------------------------------
# Source discovery
# --------------------------------------------------------------------------

QUERIES = {}

QUERIES["RawSheets"] = r"""// Every worksheet of every workbook in SourceFolder, tagged with the report it looks like.
let
    Files = Folder.Files(SourceFolder),
    Kept = Table.SelectRows(Files, each List.Contains({".xlsx", ".xlsb", ".xlsm", ".xls"}, Text.Lower([Extension]))),
    NotTemp = Table.SelectRows(Kept, each not Text.StartsWith([Name], "~$")),
    Renamed = Table.RenameColumns(NotTemp, {{"Name", "FileName"}, {"Date modified", "Modified"}}),
    WithBook = Table.AddColumn(Renamed, "Book", each Excel.Workbook([Content], null, true)),
    Sheets = Table.ExpandTableColumn(WithBook, "Book", {"Name", "Data", "Kind"}, {"SheetName", "Data", "SheetKind"}),
    OnlySheets = Table.SelectRows(Sheets, each [SheetKind] = "Sheet"),
    WithHeader = Table.AddColumn(OnlySheets, "HeaderRow", each fnHeaderRow([Data])),
    WithKind = Table.AddColumn(WithHeader, "Kind", each fnSheetKind([Data], [HeaderRow])),
    Final = Table.SelectColumns(WithKind, {"FileName", "SheetName", "Modified", "Data", "HeaderRow", "Kind"})
in
    Final"""

QUERIES["CurrentFY"] = r"""// The fiscal year the dashboard opens on: October starts a new one.
let
    Today = Date.From(DateTime.LocalNow()),
    Final = Text.From(Date.Year(Today) + (if Date.Month(Today) >= 10 then 1 else 0))
in
    Final"""


# --------------------------------------------------------------------------
# Configuration tables (edit these to match your chart of accounts)
# --------------------------------------------------------------------------

QUERIES["FundMap"] = r"""// Fund  ->  account names. Used to put TDP / AFP / Allotment under the right fund.
let
    Rows =
        {
            [Fund = "206010", Account = "AT"],
            [Fund = "206010", Account = "IDT"],
            [Fund = "206010", Account = "AFTP"],
            [Fund = "206010", Account = "EBDL"],
            [Fund = "206010", Account = "IET"],
            [Fund = "206010", Account = "SCHOOLS"],
            [Fund = "206010", Account = "IDT SUPPORT"],
            [Fund = "206010", Account = "TRAINING SUPPORT"],
            [Fund = "206010", Account = "LANGUAGE"],
            [Fund = "206010", Account = "CYBER"],
            [Fund = "206010", Account = "FOUNDRY"],
            [Fund = "206010", Account = "SRP SUPPORT"],
            [Fund = "206010", Account = "NET"],
            [Fund = "206010", Account = "NTC"],
            [Fund = "206010", Account = "TRAUMA TRAINING"],
            [Fund = "206011", Account = "OSS SCHOOLS"],
            [Fund = "206011", Account = "OSS OPS/TRAINING"],
            [Fund = "206510", Account = "ANTITERRORISM"],
            [Fund = "206510", Account = "SECURITY"],
            [Fund = "206510", Account = "TRAUMA TRAINING 2065"]
        },
    Table1 = Table.FromRecords(Rows, type table [Fund = text, Account = text]),
    WithKey = Table.AddColumn(Table1, "Account Key", each fnNormAcct([Account]), type text),
    Final = Table.SelectColumns(WithKey, {"Fund", "Account", "Account Key"})
in
    Final"""

QUERIES["ProgramMap"] = r"""// Account  ->  program page (IDT, AT, Schools, Mob).
let
    Rows =
        {
            [Program = "Mob", Account = "OSS OPS/TRAINING"],
            [Program = "Mob", Account = "MOB"],
            [Program = "Mob", Account = "MOBILIZATION"],
            [Program = "IDT", Account = "IDT"],
            [Program = "AT", Account = "AT"],
            [Program = "AT", Account = "ANNUAL TRAINING"],
            [Program = "Schools", Account = "SCHOOLS"],
            [Program = "Schools", Account = "SCHOOL"]
        },
    Table1 = Table.FromRecords(Rows, type table [Program = text, Account = text]),
    WithKey = Table.AddColumn(Table1, "Account Key", each fnNormAcct([Account]), type text),
    Final = Table.SelectColumns(WithKey, {"Program", "Account", "Account Key"})
in
    Final"""

QUERIES["ExcludedDPC"] = r"""// Internal Orders to drop from commitments, DPC spend and the FMZ3 Order join.
let
    Final = {"NGDFHDOU"}
in
    Final"""


# --------------------------------------------------------------------------
# Dimensions
# --------------------------------------------------------------------------

QUERIES["Accounts"] = r"""// Functional Area -> Account. Every spending row joins here to find its account.
let
    KeyTable = fnTable("acctkey"),
    KeyFA = fnPick(KeyTable, {"functionalarea", "functionalareafarea", "farea", "fa"}),
    KeyAcct = fnPick(KeyTable, {"account", "accountname", "acctname", "acct"}),
    FromKey = Table.FromColumns({KeyFA, KeyAcct}, {"Functional Area", "Account"}),

    FundTable = fnTable("fundkey"),
    FundFA = fnPick(FundTable, {"functionalarea", "functionalareafarea", "farea", "fa"}),
    FundAcct = fnPick(FundTable, {"account", "accountname", "acctname", "acct"}),
    FromFund = Table.FromColumns({FundFA, FundAcct}, {"Functional Area", "Account"}),

    All = Table.Combine({FromKey, FromFund}),
    Clean = Table.SelectRows(All, each [Functional Area] <> null and Text.Trim(Text.From([Functional Area])) <> "" and [Account] <> null),
    WithKeys = Table.AddColumn(Clean, "FA Key", each fnNormFA([Functional Area]), type text),
    WithAcctKey = Table.AddColumn(WithKeys, "Account Key", each fnNormAcct([Account]), type text),
    Deduped = Table.Distinct(WithAcctKey, {"FA Key"}),
    WithPg = Table.AddColumn(Deduped, "Pay Group", each
        let f = Text.From([Functional Area]), five = Text.Start(f, 5)
        in if Text.Length(five) = 5 and Text.Length(Text.Select(five, {"0" .. "9"})) = 5 then five else "", type text),
    Kept = Table.SelectColumns(WithPg, {"Functional Area", "Account", "FA Key", "Account Key", "Pay Group"}),
    Unmapped = #table(type table [Functional Area = text, Account = text, #"FA Key" = text, #"Account Key" = text, #"Pay Group" = text], {{"(unmapped)", "Unmapped", "__unmapped__", "UNMAPPED", ""}}),
    Final = Table.Combine({Kept, Unmapped})
in
    Final"""

QUERIES["Account"] = r"""// One row per account, with the fund and program page it belongs to.
let
    FromAccounts = Table.SelectColumns(Accounts, {"Account"}),
    FromFunding = Table.FromColumns({fnPick(fnTable("fundkey"), {"account", "accountname", "acctname", "acct"})}, {"Account"}),
    FromDPC = Table.FromColumns({fnPick(fnTable("dpckey"), {"account", "accountname", "acctname", "acct"})}, {"Account"}),
    FromPlan = Table.FromColumns({fnPick(fnTable("spkey"), {"account", "accountname", "acctname", "acct"})}, {"Account"}),
    All = Table.Combine({FromAccounts, FromFunding, FromDPC, FromPlan}),
    Clean = Table.SelectRows(All, each [Account] <> null and Text.Trim(Text.From([Account])) <> ""),
    WithKey = Table.AddColumn(Clean, "Account Key", each fnNormAcct([Account]), type text),
    Deduped = Table.Distinct(Table.SelectColumns(WithKey, {"Account", "Account Key"}), {"Account Key"}),
    WithFund = Table.AddColumn(Deduped, "Fund", each
        let k = [Account Key],
            hits = Table.SelectRows(FundMap, each [Account Key] = k),
            first = if Table.IsEmpty(hits) then null else hits{0}[Fund]
        in if first = null then "Unmapped" else first, type text),
    WithProgram = Table.AddColumn(WithFund, "Program", each
        let k = [Account Key],
            hits = Table.SelectRows(ProgramMap, each [Account Key] = k),
            first = if Table.IsEmpty(hits) then null else hits{0}[Program]
        in first, type text),
    Kept = Table.SelectColumns(WithProgram, {"Account", "Account Key", "Fund", "Program"}),
    Unmapped = #table(type table [Account = text, #"Account Key" = text, Fund = text, Program = text], {{"Unmapped", "UNMAPPED", "Unmapped", null}}),
    Final = Table.Combine({Kept, Unmapped})
in
    Final"""

QUERIES["DPC"] = r"""// DPC (Internal Order) key: code, description, the account it belongs to and its TDC.
let
    T = fnTable("dpckey"),
    Code = fnPick(T, {"dpc", "internalorder", "dpccode"}),
    Desc = fnPick(T, {"description", "desc", "dpcdescription"}),
    Acct = fnPick(T, {"account", "accountname", "acctname", "acct"}),
    Tdc = fnPick(T, {"tdc"}),
    Raw = Table.FromColumns({Code, Desc, Acct, Tdc}, {"DPC", "Description", "Account", "TDC"}),
    Clean = Table.SelectRows(Raw, each [DPC] <> null and Text.Trim(Text.From([DPC])) <> ""),
    WithKey = Table.AddColumn(Clean, "DPC Key", each fnNormFA([DPC]), type text),
    Deduped = Table.Distinct(WithKey, {"DPC Key"}),
    Named = Table.AddColumn(Deduped, "DPC Name", each if [Description] = null or Text.Trim(Text.From([Description])) = "" then Text.From([DPC]) else Text.From([Description]), type text),
    WithTdc = Table.AddColumn(Named, "TDC Name", each if [TDC] = null or Text.Trim(Text.From([TDC])) = "" then "No TDC" else Text.From([TDC]), type text),
    Final = Table.SelectColumns(WithTdc, {"DPC", "DPC Key", "DPC Name", "Account", "TDC Name"})
in
    Final"""

QUERIES["CommitmentItem"] = r"""// Commitment item (FIPEX) key.
let
    T = fnTable("cikey"),
    Ci = fnPick(T, {"commitmentitem", "commititem", "commitmentitemfipex", "ci"}),
    Desc = fnPick(T, {"description", "desc", "commitmentitemdescription"}),
    Raw = Table.FromColumns({Ci, Desc}, {"Commitment Item", "Description"}),
    Clean = Table.SelectRows(Raw, each [Commitment Item] <> null and Text.Trim(Text.From([Commitment Item])) <> ""),
    Final = Table.Distinct(Clean, {"Commitment Item"})
in
    Final"""

QUERIES["Units"] = r"""// Unit hierarchy: MSC -> Battalion / Unit -> UIC, resolved to names.
let
    T = fnTable("unitkey"),
    Uic = fnPick(T, {"uic", "unitidentificationcodeuic", "unitidentificationcode"}),
    Name = fnPick(T, {"unitname", "name", "unit", "unitnm", "unittitle"}),
    Msc = fnPick(T, {"msc", "majorsubordinatecommand", "majorsubordinatecmd"}),
    Bn = fnPick(T, {"battalionunit", "battalionorunit", "battalion", "bn", "unitbattalion"}),
    Level = fnPick(T, {"hierarchylevel", "level", "hierlevel"}),
    Parent = fnPick(T, {"parentuic", "parent", "higheruic", "parentunit"}),
    Raw = Table.FromColumns({Uic, Name, Msc, Bn, Level, Parent}, {"UIC", "Unit Name", "MSC", "Battalion", "Level", "Parent"}),
    Clean = Table.SelectRows(Raw, each [UIC] <> null and Text.Trim(Text.From([UIC])) <> ""),
    WithKey = Table.AddColumn(Clean, "UIC Key", each fnUnitKey([UIC]), type text),
    Deduped = Table.Distinct(WithKey, {"UIC Key"}),
    Lookup = Table.SelectColumns(Deduped, {"UIC Key", "Unit Name"}),
    WithMscKey = Table.AddColumn(Deduped, "MSC Key", each fnUnitKey([MSC]), type text),
    WithBnKey = Table.AddColumn(WithMscKey, "Battalion Key", each fnUnitKey([Battalion]), type text),
    WithParKey = Table.AddColumn(WithBnKey, "Parent Key", each fnUnitKey([Parent]), type text),
    WithMscName = Table.AddColumn(WithParKey, "MSC Name", each
        let k = [MSC Key], hit = Table.SelectRows(Lookup, each [UIC Key] = k)
        in if Table.IsEmpty(hit) then (if [MSC] = null then "" else Text.From([MSC])) else hit{0}[Unit Name], type text),
    WithBnName = Table.AddColumn(WithMscName, "Battalion Name", each
        let k = [Battalion Key], hit = Table.SelectRows(Lookup, each [UIC Key] = k)
        in if Table.IsEmpty(hit) then (if [Battalion] = null then "" else Text.From([Battalion])) else hit{0}[Unit Name], type text),
    WithLevel = Table.AddColumn(WithBnName, "Level Name", each
        if [Level] = null or Text.Trim(Text.From([Level])) = "" then
            (if [MSC Key] = [UIC Key] then "MSC" else if [Battalion Key] = [UIC Key] then "Battalion / Unit" else "UIC")
        else Text.From([Level]), type text),
    Final = Table.SelectColumns(WithLevel, {"UIC", "UIC Key", "Unit Name", "Level Name", "MSC Key", "MSC Name", "Battalion Key", "Battalion Name", "Parent Key"})
in
    Final"""

QUERIES["Month"] = r"""// Fiscal month dimension: 1 = October.
let
    Rows =
        {
            [FM = 1, Month = "October", #"Month Short" = "Oct"],
            [FM = 2, Month = "November", #"Month Short" = "Nov"],
            [FM = 3, Month = "December", #"Month Short" = "Dec"],
            [FM = 4, Month = "January", #"Month Short" = "Jan"],
            [FM = 5, Month = "February", #"Month Short" = "Feb"],
            [FM = 6, Month = "March", #"Month Short" = "Mar"],
            [FM = 7, Month = "April", #"Month Short" = "Apr"],
            [FM = 8, Month = "May", #"Month Short" = "May"],
            [FM = 9, Month = "June", #"Month Short" = "Jun"],
            [FM = 10, Month = "July", #"Month Short" = "Jul"],
            [FM = 11, Month = "August", #"Month Short" = "Aug"],
            [FM = 12, Month = "September", #"Month Short" = "Sep"]
        },
    Final = Table.FromRecords(Rows, type table [FM = number, Month = text, #"Month Short" = text])
in
    Final"""

QUERIES["Fund"] = r"""// Fund dimension: 206010, 206011, 206510.
let
    Rows =
        {
            [Sort = 1, Fund = "206010", #"Fund Name" = "206010 - Training"],
            [Sort = 2, Fund = "206011", #"Fund Name" = "206011 - OSS"],
            [Sort = 3, Fund = "206510", #"Fund Name" = "206510 - Antiterrorism"],
            [Sort = 9, Fund = "Unmapped", #"Fund Name" = "Not on the fund map"]
        },
    Final = Table.FromRecords(Rows, type table [Sort = number, Fund = text, #"Fund Name" = text])
in
    Final"""

QUERIES["View"] = r"""// Disconnected table driving the TDP / AFP / Allotment switch.
let
    Rows =
        {
            [Sort = 1, View = "TDP", #"View Help" = "Full-year funding. Execution counts commitments."],
            [Sort = 2, View = "AFP", #"View Help" = "Funding through a date. Execution is obligations plus disbursements."],
            [Sort = 3, View = "Allotment", #"View Help" = "Funding available now. Execution is obligations plus disbursements."]
        },
    Final = Table.FromRecords(Rows, type table [Sort = number, View = text, #"View Help" = text])
in
    Final"""


# --------------------------------------------------------------------------
# Facts
# --------------------------------------------------------------------------

QUERIES["Funding"] = r"""// TDP / AFP / Allotment per account per fiscal year.
let
    T = fnTable("fundkey"),
    Acct = fnPick(T, {"account", "accountname", "acctname", "acct"}),
    Fy = fnPick(T, {"fiscalyear", "fy"}),
    Tdp = fnPick(T, {"tdp"}),
    Afp = fnPick(T, {"afp"}),
    Allot = fnPick(T, {"allotment", "allot", "allotted", "allotmentamt", "allotmentamount", "allotments"}),
    Sag = fnPick(T, {"sag"}),
    Mdep = fnPick(T, {"mdep"}),
    Raw = Table.FromColumns({Acct, Fy, Tdp, Afp, Allot, Sag, Mdep}, {"Account", "FY", "TDP", "AFP", "Allotment", "SAG", "MDEP"}),
    Clean = Table.SelectRows(Raw, each [Account] <> null and Text.Trim(Text.From([Account])) <> "" and not Text.StartsWith(Text.Lower(Text.From([Account])), "total")),
    WithAmounts = Table.TransformColumns(Clean, {{"TDP", each fnAmount(_), type number}, {"AFP", each fnAmount(_), type number}, {"Allotment", each fnAmount(_), type number}}),
    WithFy = Table.AddColumn(WithAmounts, "Fiscal Year", each
        let y = fnFiscalYear([FY]) in if y = null then CurrentFY else y, type text),
    WithKey = Table.AddColumn(WithFy, "Account Key", each fnNormAcct([Account]), type text),
    Final = Table.SelectColumns(WithKey, {"Account", "Account Key", "Fiscal Year", "TDP", "AFP", "Allotment", "SAG", "MDEP"})
in
    Final"""

QUERIES["SOF Base"] = r"""// Status of Funds export, parsed. Signs flipped; Obligation = Total Expenditure - Disbursement.
let
    T = fnTable("export"),
    Doc = fnPick(T, {"contractdocno"}),
    Ci = fnPick(T, {"commitmentitem", "commitmentitemfipex"}),
    Fa = fnPick(T, {"functionalareafarea", "functionalarea"}),
    Appn = fnPick(T, {"appropriationtype", "appropriation"}),
    FundRaw = fnPick(T, {"fund", "fundfincode", "fundfinds", "fundfonds", "fundcode"}),
    Fy = fnPick(T, {"fiscalyear"}),
    Fm = fnPick(T, {"fiscalmonth", "fiscalmonthno", "fiscalmonthnumber", "fiscalmo"}),
    Fm2 = fnPick(T, {"fiscalperiod", "fiscalper", "periodperio", "postingperiod", "period"}),
    Pdate = fnPick(T, {"postingdateinthedocumentbudat", "postingdate"}),
    Com = fnPick(T, {"commitmentamtcum", "commitments", "totalexpenditure", "totalexpenditures"}),
    Disb = fnPick(T, {"disbursementamtcum", "disbursements"}),
    Uic = fnPick(T, {"uic", "unitidentificationcodeuic", "unitidentificationcode"}),
    Raw = Table.FromColumns({Doc, Ci, Fa, Appn, FundRaw, Fy, Fm, Fm2, Pdate, Com, Disb, Uic},
        {"Document", "Commitment Item", "Functional Area", "Appropriation", "Fund Raw", "FY Raw", "FM1", "FM2", "Posting Date", "Commitment Raw", "Disbursement Raw", "UIC"}),
    NotAllobj = Table.SelectRows(Raw, each [Commitment Item] = null or Text.Upper(Text.Trim(Text.From([Commitment Item]))) <> "ALLOBJ"),
    WithAmounts = Table.TransformColumns(NotAllobj, {{"Commitment Raw", each fnAmount(_), type number}, {"Disbursement Raw", each fnAmount(_), type number}}),
    Flipped = Table.TransformColumns(WithAmounts, {{"Commitment Raw", each if _ = null then 0 else -_, type number}, {"Disbursement Raw", each if _ = null then 0 else -_, type number}}),
    WithOblig = Table.AddColumn(Flipped, "Obligation", each [Commitment Raw] - [Disbursement Raw], type number),
    WithFy = Table.AddColumn(WithOblig, "FY", each
        let y = fnFiscalYear([FY Raw]) in if y = null then CurrentFY else y, type text),
    WithFm = Table.AddColumn(WithFy, "FM", each
        let a = fnFiscalMonth([FM1]), b = if a = null then fnFiscalMonth([FM2]) else a
        in if b = null then fnFiscalMonth([Posting Date]) else b, Int64.Type),
    WithFAKey = Table.AddColumn(WithFm, "FA Key", each fnNormFA([Functional Area]), type text),
    WithAcct = Table.AddColumn(WithFAKey, "Account", each
        let k = [FA Key], hit = Table.SelectRows(Accounts, each [FA Key] = k)
        in if Table.IsEmpty(hit) then "Unmapped" else hit{0}[Account], type text),
    WithDocKey = Table.AddColumn(WithAcct, "Document Key", each fnNormDoc([Document]), type text),
    WithUicKey = Table.AddColumn(WithDocKey, "UIC Key", each fnUnitKey([UIC]), type text),
    Final = Table.SelectColumns(WithUicKey, {"Document", "Document Key", "Commitment Item", "Functional Area", "FA Key", "Account", "Appropriation", "Fund Raw", "FY", "FM", "Commitment Raw", "Disbursement Raw", "Obligation", "UIC", "UIC Key"})
in
    Final"""

QUERIES["SOF"] = r"""// Status of Funds with the FMZ3 Order (DPC) attached, split when a document carries several.
let
    Orders = Table.SelectRows(FMZ3, each [Document Key] <> "" and [Order Key] <> "" and not List.Contains(ExcludedDPC, [Order Key])),
    ByDocOrder = Table.Group(Orders, {"Document Key", "Order"}, {{"Order Total", each List.Sum([Amount Total]), type number}}),
    DocTotals = Table.Group(ByDocOrder, {"Document Key"}, {{"Doc Total", each List.Sum([Order Total]), type number}}),
    WithTotal = Table.Join(ByDocOrder, "Document Key", DocTotals, "Document Key", JoinKind.Inner),
    WithShare = Table.AddColumn(WithTotal, "Share", each if [Doc Total] = null or [Doc Total] = 0 then 1 else [Order Total] / [Doc Total], type number),
    Keys = Table.SelectColumns(WithShare, {"Document Key", "Order", "Share"}),
    Merged = Table.NestedJoin(SOF Base, {"Document Key"}, Keys, {"Document Key"}, "OrderRows", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Merged, "OrderRows", {"Order", "Share"}, {"DPC", "Share"}),
    WithShareFinal = Table.AddColumn(Expanded, "Share Final", each if [Share] = null then 1 else [Share], type number),
    WithOblig = Table.AddColumn(WithShareFinal, "Obligation", each [Obligation] * [Share Final], type number),
    WithDisb = Table.AddColumn(WithOblig, "Disbursement", each [Disbursement Raw] * [Share Final], type number),
    WithCommit = Table.AddColumn(WithDisb, "Commitment", each [Commitment Raw] * [Share Final], type number),
    Final = Table.SelectColumns(WithCommit, {"Document", "Document Key", "Commitment Item", "Functional Area", "FA Key", "Account", "Appropriation", "Fund Raw", "FY", "FM", "Commitment", "Disbursement", "Obligation", "UIC", "UIC Key", "DPC"})
in
    Final"""

QUERIES["Commitments"] = r"""// Checkbook drill down. Commitment rows feed execution; Obligation rows feed DPC tracking only.
let
    T = fnTable("commit"),
    Entry = fnPick(T, {"entrytype"}),
    Amount = fnPick(T, {"amount"}),
    Io = fnPick(T, {"internalorder", "dpc"}),
    Pg = fnPick(T, {"paygroup", "paygrp"}),
    Fa = fnPick(T, {"functionalarea", "functionalareafarea", "farea"}),
    Acct = fnPick(T, {"account", "accountname", "acctname", "acct"}),
    Sdn = fnPick(T, {"sdn"}),
    Fund = fnPick(T, {"fund"}),
    Uic = fnPick(T, {"uic", "unitidentificationcodeuic", "unitidentificationcode"}),
    Jd = fnPick(T, {"journaldate"}),
    Raw = Table.FromColumns({Entry, Amount, Io, Pg, Fa, Acct, Sdn, Fund, Uic, Jd},
        {"Entry Type", "Amount", "DPC", "Pay Group", "Functional Area", "Report Account", "SDN", "Fund Raw", "UIC", "Journal Date"}),
    Typed = Table.AddColumn(Raw, "Type", each
        if [Entry Type] = null then null
        else if Text.Contains(Text.Lower(Text.From([Entry Type])), "commit") then "Commitment"
        else if Text.Contains(Text.Lower(Text.From([Entry Type])), "oblig") then "Obligation"
        else null, type text),
    Kept = Table.SelectRows(Typed, each [Type] <> null),
    WithAmounts = Table.TransformColumns(Kept, {{"Amount", each fnAmount(_), type number}}),
    WithDPCKey = Table.AddColumn(WithAmounts, "DPC Key", each fnNormFA([DPC]), type text),
    KeptRows = Table.SelectRows(WithDPCKey, each not List.Contains(ExcludedDPC, [DPC Key])),
    NetByType = Table.Group(KeptRows, {"Type"}, {{"Net", each List.Sum(List.RemoveNulls([Amount])), type number}}),
    WithNet = Table.Join(KeptRows, "Type", NetByType, "Type", JoinKind.Inner),
    Signed = Table.AddColumn(WithNet, "Amount Signed", each if [Amount] = null then null else if [Net] < 0 then -[Amount] else [Amount], type number),
    WithFAKey = Table.AddColumn(Signed, "FA Key", each fnNormFA([Functional Area]), type text),
    WithAcct = Table.AddColumn(WithFAKey, "Account", each
        let dk = [DPC Key], fa = [FA Key],
            byDpc = Table.SelectRows(DPC, each [DPC Key] = dk),
            byFa = Table.SelectRows(Accounts, each [FA Key] = fa)
        in
            if not Table.IsEmpty(byDpc) and byDpc{0}[Account] <> null then byDpc{0}[Account]
            else if not Table.IsEmpty(byFa) then byFa{0}[Account]
            else if [Report Account] <> null and Text.Trim(Text.From([Report Account])) <> "" then Text.From([Report Account])
            else "Unmapped", type text),
    WithUicKey = Table.AddColumn(WithAcct, "UIC Key", each fnUnitKey([UIC]), type text),
    Final = Table.SelectColumns(WithUicKey, {"Type", "Entry Type", "DPC", "DPC Key", "Account", "Amount Signed", "SDN", "Fund Raw", "Pay Group", "UIC", "UIC Key", "Journal Date"})
in
    Final"""

QUERIES["FMZ3"] = r"""// FMZ3 unliquidated report: open commitments, aged from the posting date.
let
    T = fnTable("fmz3"),
    Open = fnPick(T, {"amountopentc", "amountopen"}),
    Total = fnPick(T, {"amounttotaltc", "amounttotal"}),
    Post = fnPick(T, {"postingdate"}),
    DocDate = fnPick(T, {"documentdate"}),
    Fmz = fnPick(T, {"earmarkedfunds", "earmarkedfundsdocument"}),
    Fa = fnPick(T, {"functionalarea", "functionalareafarea", "farea"}),
    Order = fnPick(T, {"order", "internalorder"}),
    Ci = fnPick(T, {"commitmentitem"}),
    Hdr = fnPick(T, {"documentheadertext", "headertext"}),
    Dt = fnPick(T, {"documenttype"}),
    Supplier = fnPick(T, {"supplier", "vendor"}),
    Raw = Table.FromColumns({Open, Total, Post, DocDate, Fmz, Fa, Order, Ci, Hdr, Dt, Supplier},
        {"Amount Open", "Amount Total", "Posting Date", "Document Date", "Earmarked Funds", "Functional Area", "Order", "Commitment Item", "Header Text", "Document Type", "Supplier"}),
    WithAmounts = Table.TransformColumns(Raw, {{"Amount Open", each fnAmount(_), type number}, {"Amount Total", each fnAmount(_), type number}}),
    Absed = Table.TransformColumns(WithAmounts, {{"Amount Open", each if _ = null then null else Number.Abs(_), type number}, {"Amount Total", each if _ = null then null else Number.Abs(_), type number}}),
    WithDates = Table.TransformColumns(Absed, {{"Posting Date", each try Date.From(_) otherwise null, type date}, {"Document Date", each try Date.From(_) otherwise null, type date}}),
    WithFAKey = Table.AddColumn(WithDates, "FA Key", each fnNormFA([Functional Area]), type text),
    WithOrderKey = Table.AddColumn(WithFAKey, "Order Key", each fnNormFA([Order]), type text),
    WithAcct = Table.AddColumn(WithOrderKey, "Account", each
        let fa = [FA Key], ok = [Order Key],
            byFa = Table.SelectRows(Accounts, each [FA Key] = fa),
            byDpc = Table.SelectRows(DPC, each [DPC Key] = ok)
        in
            if not Table.IsEmpty(byFa) then byFa{0}[Account]
            else if not Table.IsEmpty(byDpc) then byDpc{0}[Account]
            else "Unmapped", type text),
    WithDocKey = Table.AddColumn(WithAcct, "Document Key", each fnNormDoc([Earmarked Funds]), type text),
    Final = Table.SelectColumns(WithDocKey, {"Earmarked Funds", "Document Key", "Amount Open", "Amount Total", "Posting Date", "Document Date", "Order", "Order Key", "Commitment Item", "Functional Area", "FA Key", "Account", "Header Text", "Document Type", "Supplier"})
in
    Final"""

QUERIES["SpendPlanKey"] = r"""// Prioritization -> Account (the Spend Plan tab of the master key).
let
    T = fnTable("spkey"),
    Prio = fnPick(T, {"prioritization", "priority", "prioritisation"}),
    Acct = fnPick(T, {"account", "accountname", "acctname", "acct"}),
    Raw = Table.FromColumns({Prio, Acct}, {"Prioritization", "Account"}),
    Clean = Table.SelectRows(Raw, each [Prioritization] <> null and Text.Trim(Text.From([Prioritization])) <> "" and [Account] <> null),
    WithKey = Table.AddColumn(Clean, "Prioritization Key", each fnNormAcct([Prioritization]), type text),
    Final = Table.Distinct(Table.SelectColumns(WithKey, {"Prioritization", "Prioritization Key", "Account"}), {"Prioritization Key"})
in
    Final"""

QUERIES["SpendPlan"] = r"""// Spend plan, unpivoted to one row per account, prioritization and fiscal month.
let
    T = fnTable("plan"),
    Headers = Table.ColumnNames(T),
    MonthCols = List.Select(Headers, each fnFiscalMonth(_) <> null),
    Unpivoted =
        if List.IsEmpty(MonthCols) then
            #table({"Header", "Amount"}, {})
        else
            Table.Unpivot(T, MonthCols, "Header", "Amount"),
    WithFM = Table.AddColumn(Unpivoted, "FM", each fnFiscalMonth([Header]), Int64.Type),
    WithAmount = Table.AddColumn(WithFM, "Value", each fnAmount([Amount]), type number),
    Prio = fnPick(WithAmount, {"prioritization", "priority", "prioritisation"}),
    Acct = fnPick(WithAmount, {"account", "accountname", "acctname", "acct"}),
    Fy = fnPick(WithAmount, {"fiscalyear", "fy"}),
    Labelled = Table.FromColumns({Prio, Acct, Fy, Table.Column(WithAmount, "FM"), Table.Column(WithAmount, "Value")},
        {"Prioritization", "Account", "FY Raw", "FM", "Value"}),
    Clean = Table.SelectRows(Labelled, each [Value] <> null and [FM] <> null),
    WithAcct = Table.AddColumn(Clean, "Account Final", each
        let pk = fnNormAcct([Prioritization]), ak = fnNormAcct([Account]),
            byPrio = Table.SelectRows(SpendPlanKey, each [Prioritization Key] = pk),
            byAcct = Table.SelectRows(Account, each [Account Key] = ak)
        in
            if not Table.IsEmpty(byPrio) then byPrio{0}[Account]
            else if not Table.IsEmpty(byAcct) then byAcct{0}[Account]
            else if ak <> "" then [Account]
            else "Unmapped", type text),
    WithFy = Table.AddColumn(WithAcct, "Fiscal Year", each
        let y = fnFiscalYear([FY Raw]) in if y = null then CurrentFY else y, type text),
    Final = Table.SelectColumns(Table.RenameColumns(WithFy, {{"Account Final", "Account"}}),
        {"Account", "Prioritization", "Fiscal Year", "FM", "Value"})
in
    Final"""


# --------------------------------------------------------------------------
# Fiscal year dimension (built from whatever the facts contain)
# --------------------------------------------------------------------------

QUERIES["_Measures"] = r"""// A one-column, no-row table whose only job is to hold the measures.
let
    Final = #table(type table [Placeholder = text], {})
in
    Final"""

QUERIES["FY"] = r"""// One row per fiscal year found in the data, plus the current one.
let
    All = List.Combine({Table.Column(SOF, "FY"), Table.Column(Funding, "Fiscal Year"), Table.Column(SpendPlan, "Fiscal Year"), {CurrentFY}}),
    Clean = List.Select(All, each _ <> null and Text.Trim(_) <> ""),
    Years = List.Distinct(List.Sort(Clean)),
    Rows = List.Transform(Years, (y) => [FY = y, #"FY Label" = "FY" & y, #"FY Start Date" = #date(Number.From(y) - 1, 10, 1), #"FY End Date" = #date(Number.From(y), 9, 30)]),
    Final = Table.FromRecords(Rows, type table [FY = text, #"FY Label" = text, #"FY Start Date" = date, #"FY End Date" = date])
in
    Final"""


ALL_QUERIES = {}
ALL_QUERIES.update(HELPERS)
ALL_QUERIES.update(QUERIES)

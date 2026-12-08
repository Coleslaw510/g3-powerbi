# PBIR / TMDL format notes (verified Dec 2026)

Sources
- https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report
- https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset
- Schemas downloaded to /home/ubuntu/pbir-schemas (from github.com/microsoft/json-schemas,
  path fabric/item/report/definition/<area>/<version>/schema.json)
- Working examples: /home/ubuntu/work/power-bi-agentic-development/plugins/pbip/skills/
  (pbir-format/examples/K201-MonthSlicer.Report, examples/visuals/default/*.json,
   tmdl/examples/SpaceParts.SemanticModel)

## PBIP root file  (<Name>.pbip)
```json
{ "version": "1.0",
  "artifacts": [ { "report": { "path": "G3 Dashboard.Report" } } ],
  "settings": { "enableAutoRecovery": true } }
```

## .platform (inside each .Report / .SemanticModel folder)
```json
{ "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
  "metadata": { "type": "SemanticModel", "displayName": "G3 Dashboard" },
  "config": { "version": "2.0", "logicalId": "<GUID>" } }
```
type is "SemanticModel" or "Report".

## definition.pbir (in .Report)
```json
{ "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
  "version": "4.0",
  "datasetReference": { "byPath": { "path": "../G3 Dashboard.SemanticModel" } } }
```

## definition.pbism (in .SemanticModel)
```json
{ "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
  "version": "4.0", "settings": {} }
```

## Report definition folder
```
definition/version.json          REQUIRED  {"$schema": ".../versionMetadata/1.0.0/schema.json","version":"2.0.0"}
definition/report.json           REQUIRED  report schema 3.3.0 (required: $schema, themeCollection)
definition/pages/pages.json      optional  pagesMetadata 1.1.0 (pageOrder[], activePageName)
definition/pages/<Page>/page.json          page schema 2.1.0
   required: $schema, name, displayName, displayOption, height, width
definition/pages/<Page>/visuals/<Visual>/visual.json   visualContainer 2.13.0
   required: $schema, name, position {x,y,z,height,width,tabOrder}
```
Page folder name must match ^[\w-]+$ and equal the `name` field. Names with spaces or
dots are silently ignored by Desktop. pages.json pageOrder references the slug.

report.json themeCollection example:
```json
"themeCollection": {
  "baseTheme": { "name": "CY24SU10", "reportVersionAtImport": "5.55", "type": "SharedResources" },
  "customTheme": { "name": "G3.json", "type": "RegisteredResources" }
}
```
plus `"resourcePackages": [{"name":"SharedResources","type":"SharedResources","items":[{"name":"CY24SU10","path":"BaseThemes/CY24SU10.json","type":"BaseTheme"}]},
{"name":"RegisteredResources","type":"RegisteredResources","items":[{"name":"G3.json","path":"G3.json","type":"CustomTheme"}]}]`
Resources resolve to <Report>/StaticResources/<package>/<item.path>.

## visual.json essentials
```json
{ "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.13.0/schema.json",
  "name": "a1", "position": {"x":0,"y":0,"z":0,"height":100,"width":200,"tabOrder":0},
  "visual": {
    "visualType": "barChart",
    "query": { "queryState": { "Category": {"projections":[ ... ]}, "Y": {"projections":[ ... ]} },
               "sortDefinition": { "sort": [ {"field": {...}, "direction": "Descending"} ] } },
    "objects": { ... },              // data-point / per-visual formatting
    "visualContainerObjects": { ... } // title, background, border
  } }
```
Field reference:
```json
{ "field": { "Column": { "Expression": { "SourceRef": { "Entity": "Table" } }, "Property": "Column" } },
  "queryRef": "Table.Column", "nativeQueryRef": "Column", "active": true }
{ "field": { "Measure": { "Expression": { "SourceRef": { "Entity": "Table" } }, "Property": "Measure" } },
  "queryRef": "Table.Measure", "nativeQueryRef": "Measure" }
```
Formatting object property shape:
```json
"objects": { "labels": [ { "properties": { "show": { "expr": { "Literal": { "Value": "true" } } } } } ] }
```
Literal values are typed text: "true", "123D", "'Text'", "#hexcolor".

Common visualType strings: card, cardVisual, barChart, columnChart, lineChart,
clusteredColumnChart, stackedBarChart, tableEx, pivotTable, slicer, textbox,
kpi, gauge, comboChart, donutChart, shape, actionButton, pageNavigator.

## TMDL
```
definition/database.tmdl   database <Name>
                             id: <guid>
                             compatibilityLevel: 1702
                             compatibilityMode: powerBI
                             language: 1033
definition/model.tmdl      model Model
                             culture: en-US
                             defaultPowerBIDataSourceVersion: powerBI_V3
                             sourceQueryCulture: en-US
                             annotation PBI_QueryOrder = ["a","b"]
                             ref table X
                             ref table Y
definition/expressions.tmdl  expression Name = "value" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
definition/relationships.tmdl relationship <guid>
                                fromColumn: T.Col
                                toColumn: D.Col
definition/tables/<T>.tmdl
```
Indentation: one TAB per level. `///` immediately above a declaration sets its description.

Table file skeleton (M partition):
```
table Sales
	lineageTag: <guid>

	measure 'Total' = SUM ( Sales[Amount] )
		formatString: \$#,0
		lineageTag: <guid>

	column Amount
		dataType: double
		lineageTag: <guid>
		summarizeBy: sum
		sourceColumn: Amount

	partition Sales = m
		mode: import
		source =
				let
					Source = ...
				in
					Source
```
`source =` sits at 2 tabs; the M body at 4 tabs; a blank line after the block.
Calculated column: `column X = <DAX>` then `dataType:`, `lineageTag:`.
Calculated table: `partition T = calculated` + `source = ```<DAX>``` `.
Hierarchy:
```
	hierarchy 'Unit Tree'
		lineageTag: <guid>

		level MSC
			lineageTag: <guid>
			column: 'MSC Name'

		level UIC
			lineageTag: <guid>
			column: 'Unit Name'
```
Column properties used: dataType (string, double, int64, dateTime, boolean),
formatString, summarizeBy (none/sum), isHidden, sortByColumn, sourceColumn,
displayFolder, description via `///`.

## M gotchas confirmed
- `Table.Unpivot(tbl, listOfColumns, "Attribute", "Value")` exists.
- `Table.Join(t1, key1, t2, key2, JoinKind.Inner)` — keys may be column-name text.
- Inside `Table.AddColumn(..., each ...)`, a nested `each` shadows the outer `_`;
  capture the outer row value in a `let` first.
- Duplicate `let` variable names in one expression are an error.
- `Text.Select(s, {"0".."9"})` is the digit filter idiom.

## Corrections found by opening the project in Desktop

**TMDL has no `//` comment line type.** Only `///` descriptions are understood.
A `//` line anywhere in a `.tmdl` file fails the whole model load with
`Parsing error type - InvalidLineType / Unexpected line type: Other!`. Comments
in the source M are therefore dropped when emitting, and `emit_tmdl.sanitize`
strips any that survive.

**Indent expression bodies with tabs.** TMDL resolves nesting by indentation, so
a body indented with four spaces sits at the same depth as a depth-1 property if
the parser counts a tab as four columns. Every expression body is emitted at two
tabs plus its own relative indentation.

**A named expression cannot hold a table.** Helper queries that are not tables
(`RawSheets`, `CurrentFY`, `FundMap`, `ProgramMap`, `ExcludedDPC`, `SOF Base`)
are emitted as zero-argument functions, `expression fnX = () => ...`, and their
references rewritten to `fnX()`.

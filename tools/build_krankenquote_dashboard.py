"""Build the Excel dashboard using the template's ODBC source and placeholder names.

Requires Excel Desktop and pywin32. Names are censored by SQL before import.
Usage: python tools/build_krankenquote_dashboard.py --template PATH --output PATH
"""
from pathlib import Path
import argparse
import base64
import io
import re
import struct
import zipfile
import xml.etree.ElementTree as ET
import win32com.client

ROOT = Path(__file__).resolve().parents[1]

def connection_from_template(path):
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.startswith('customXml/item') or not name.endswith('.xml'):
                continue
            element = ET.fromstring(archive.read(name))
            if element.tag.rsplit('}',1)[-1] != 'DataMashup':
                continue
            raw = base64.b64decode(element.text)
            length = struct.unpack_from('<I', raw, 4)[0]
            with zipfile.ZipFile(io.BytesIO(raw[8:8+length])) as mashup:
                formula = mashup.read('Formulas/Section1.m').decode('utf-8-sig')
                match = re.search(r'Odbc\.Query\("((?:""|[^"])*)"', formula)
                if match:
                    return match.group(1).replace('""', '"')
    raise ValueError('No Odbc.Query connection in template')

def m_string(text):
    return '"' + text.replace('#', '#(#)').replace('"','""').replace('\r','').replace('\n','#(lf)') + '"'

def color(hexcode):
    return int(hexcode[0:2],16) + int(hexcode[2:4],16)*256 + int(hexcode[4:6],16)*65536

def build(template, output):
    connection = connection_from_template(template)
    sql = (ROOT / 'reports/krankenquote_bradford.sql').read_text(encoding='utf-8')
    formula = ('let\n Quelle = Odbc.Query(' + m_string(connection) + ', ' + m_string(sql)
               + '),\n'
               ' Typen = Table.TransformColumnTypes(Quelle, {{"persnr", type text}, '
               '{"zeitraum_von", type date}, {"zeitraum_bis", type date}, {"stand", type date}})\nin Typen')
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    excel = win32com.client.DispatchEx('Excel.Application')
    excel.Visible = False
    excel.DisplayAlerts = False
    workbook = excel.Workbooks.Add()
    try:
        # Preserve the template's classification; mandatory-label policies can
        # otherwise cancel SaveAs silently for a new workbook.
        source = excel.Workbooks.Open(str(Path(template).resolve()), UpdateLinks=0, ReadOnly=True)
        try:
            label = source.SensitivityLabel.GetLabel()
            if label.LabelId:
                workbook.SensitivityLabel.SetLabel(label, label)
        finally:
            source.Close(False)
        workbook.Activate()
        while workbook.Worksheets.Count > 1:
            workbook.Worksheets(workbook.Worksheets.Count).Delete()
        dash = workbook.Worksheets(1); dash.Name = 'Dashboard'
        data = workbook.Worksheets.Add(After=dash); data.Name = 'Mitarbeiter'
        notes = workbook.Worksheets.Add(After=data); notes.Name = 'Hinweise'
        workbook.Queries.Add('Krankenquote', formula)
        table = data.ListObjects.Add(0,
            'OLEDB;Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;Location=Krankenquote;Extended Properties=""',
            None, 1, data.Range('A1'))
        table.Name = 'tblKrank'
        query = table.QueryTable
        query.CommandType = 2; query.CommandText = 'SELECT * FROM [Krankenquote]'
        query.BackgroundQuery = False
        query.RefreshOnFileOpen = False
        query.RefreshStyle = 1
        print('SQL wird ueber Power Query geladen (mit zensierten Namen).', flush=True)
        query.Refresh(False)
        print('Power Query geladen; Dashboard wird erstellt.', flush=True)
        table.TableStyle = 'TableStyleMedium2'
        navy=color('102D43'); teal=color('007F86'); light=color('EAF3F5'); muted=color('537080')
        for sheet in (dash, data, notes):
            sheet.Cells.Font.Name='Aptos'; sheet.Cells.Font.Size=11
            sheet.Tab.Color=teal
        dash.Range('A1:O56').Interior.Color=color('F5F8FB')
        dash.Columns('A').ColumnWidth=5
        dash.Columns('B').ColumnWidth=16
        dash.Columns('C').ColumnWidth=23
        dash.Columns('D:H').ColumnWidth=13
        dash.Columns('I').ColumnWidth=3
        dash.Columns('J:O').ColumnWidth=12
        dash.Rows('1:56').RowHeight=16.5
        decimal = excel.DecimalSeparator
        thousands = excel.ThousandsSeparator
        integer_format = '#' + thousands + '##0'
        percent_format = '0' + decimal + '0%'
        locale_codes = excel.International
        date_format = locale_codes[20]*2 + '.' + locale_codes[19]*2 + '.' + locale_codes[18]*4
        def band(address,text,bg=navy,fg=color('FFFFFF'),size=12):
            r=dash.Range(address); r.Merge(); r.Value=text
            r.Interior.Color=bg; r.Font.Color=fg; r.Font.Bold=True; r.Font.Size=size
        band('A1:O2','KRANKENQUOTE / BRADFORD',size=23)
        dash.Range('B3:H3').Merge()
        def date_text(expr):
            return f'TEXT(DAY({expr}),"00")&"."&TEXT(MONTH({expr}),"00")&"."&YEAR({expr})'
        dash.Range('B3').Formula='="Zeitraum: "&'+date_text('MIN(tblKrank[zeitraum_von])')+'&" – "&'+date_text('MAX(tblKrank[zeitraum_bis])')
        dash.Range('J3:O3').Merge()
        dash.Range('J3').Formula='="Datenstand: "&'+date_text('MAX(tblKrank[stand])')
        cards=[('B5:D5','B6:D7','Krankenquote gesamt','=IFERROR(SUM(tblKrank[krankentage])/SUM(tblKrank[solltage]),0)','0.0%'),
               ('F5:H5','F6:H7','Krankentage','=SUM(tblKrank[krankentage])','#,##0'),
               ('J5:L5','J6:L7','Krankheitsfälle','=SUM(tblKrank[krankheitsfaelle])','#,##0'),
               ('M5:O5','M6:O7','Mitarbeiter','=COUNT(tblKrank[solltage])','#,##0')]
        for label,area,text,expr,fmt in cards:
            band(label,text,bg=light,fg=muted,size=10)
            r=dash.Range(area); r.Merge(); r.Formula=expr
            r.Font.Size=25; r.Font.Bold=True; r.Font.Color=navy; r.Interior.Color=light
            r.NumberFormatLocal=percent_format if fmt=='0.0%' else integer_format
        band('A9:H9','TOP 10 MITARBEITER')
        dash.Range('B10').Value='Sortieren nach:'
        dash.Range('C10:D10').Merge(); dash.Range('C10').Value='Krankheitsfälle'
        dash.Range('Z1:Z3').Value=(('Krankheitsfälle',),('Krankentage',),('Bradfordfaktor',))
        dash.Columns('Z').Hidden=True
        dash.Range('C10').Validation.Add(3,1,1,'=$Z$1:$Z$3')
        dash.Range('C10:D10').Interior.Color=color('D5ECEF')
        headers=['Rang','PersNr','Name (Platzhalter)','Fälle','Krankentage','Solltage','Quote','Bradford']
        dash.Range('A12:H12').Value=(tuple(headers),)
        dash.Range('A12:H12').Interior.Color=navy; dash.Range('A12:H12').Font.Color=color('FFFFFF')
        dash.Range('A12:H12').Font.Bold=True
        rank='IF($C$10="Krankentage",tblKrank[rang_tage],IF($C$10="Bradfordfaktor",tblKrank[rang_bradford],tblKrank[rang_faelle]))'
        fields=['persnr','name_platzhalter','krankheitsfaelle','krankentage','solltage','krankenquote','bradfordfaktor']
        for row in range(13,23):
            dash.Cells(row,1).Value=row-12
            for col,field in enumerate(fields,2):
                dash.Cells(row,col).Formula=f'=IFERROR(INDEX(tblKrank[{field}],MATCH($A{row},{rank},0)),"")'
            if row%2:
                dash.Range(f'A{row}:H{row}').Interior.Color=light
        dash.Range('G13:G22').NumberFormatLocal=percent_format
        dash.Range('D13:F22').NumberFormat='0'
        dash.Range('H13:H22').NumberFormatLocal=integer_format
        dash.Range('B13:B22').NumberFormat='@'
        dash.Range('B24:H25').Merge()
        dash.Range('B24').Value='Top 10 nach Auswahl · Gleichstände: zweites Merkmal, dann PersNr. Namen sind Platzhalter.'
        dash.Range('B24').WrapText=True; dash.Range('B24').Font.Color=muted; dash.Range('B24').Font.Size=10
        band('J9:O9','ZUSAMMENHANG')
        dash.Range('J10:M10').Merge(); dash.Range('J10').Value='Pearson r (alle MA):'
        dash.Range('N10:O10').Merge()
        dash.Range('N10').Formula='=IFERROR(CORREL(tblKrank[krankheitsfaelle],tblKrank[krankentage]),"–")'
        dash.Range('N10').NumberFormatLocal='0'+decimal+'00'; dash.Range('N10').Font.Bold=True
        dash.Range('J12:O15').Merge()
        dash.Range('J12').Value='Bradford = Fälle² × Krankentage\nQuote = Krankentage / Solltage\nGesamtquote ist nach Solltagen gewichtet.'
        dash.Range('J12').WrapText=True; dash.Range('J12').Font.Color=navy
        dash.Range('J17:O22').Merge()
        dash.Range('J17').Formula='="Fallzählung heuristisch aus Änderungsprotokoll. "&SUM(tblKrank[faelle_ersatz])&" Fälle aus zusammenhängenden Krankentagen ohne passende Historie. Wochenenden / Feiertage unterbrechen diese nicht."'
        dash.Range('J17').WrapText=True; dash.Range('J17').Font.Size=10; dash.Range('J17').Font.Color=muted
        # Workbook names grow with the query table on subsequent refreshes.
        for name,field in [('FallX','krankheitsfaelle'),('TageY','krankentage')]:
            workbook.Names.Add(Name=name,RefersTo='=tblKrank['+field+']')
        scatter=dash.ChartObjects().Add(dash.Range('A27').Left,dash.Range('A27').Top,dash.Range('A27:H27').Width,230).Chart
        scatter.ChartType=-4169
        series=scatter.SeriesCollection().NewSeries(); series.Name='Alle Mitarbeiter'
        series.XValues='=\''+workbook.Name+'\'!FallX'; series.Values='=\''+workbook.Name+'\'!TageY'
        series.MarkerStyle=8; series.MarkerSize=6
        series.Format.Line.Visible=0; series.MarkerForegroundColor=teal; series.MarkerBackgroundColor=teal
        top=scatter.SeriesCollection().NewSeries(); top.Name='Top 10 (Rang)'
        top.XValues="=Dashboard!$D$13:$D$22"; top.Values="=Dashboard!$E$13:$E$22"
        top.MarkerStyle=8; top.MarkerSize=9; top.Format.Line.Visible=0
        top.MarkerForegroundColor=color('ED8B23'); top.MarkerBackgroundColor=color('ED8B23')
        top.ApplyDataLabels()
        for i in range(1,11):
            top.Points(i).DataLabel.Formula=f'=Dashboard!$A${i+12}'
            top.Points(i).DataLabel.Font.Size=8
        scatter.HasTitle=True; scatter.ChartTitle.Text='Krankheitsfälle × Krankentage'
        scatter.Axes(1).HasTitle=True; scatter.Axes(1).AxisTitle.Text='Krankheitsfälle'
        scatter.Axes(2).HasTitle=True; scatter.Axes(2).AxisTitle.Text='Krankentage (Arbeitstage)'
        scatter.Axes(1).MinimumScale=0; scatter.Axes(2).MinimumScale=0
        scatter.Legend.Position=-4107
        bars=dash.ChartObjects().Add(dash.Range('J27').Left,dash.Range('J27').Top,dash.Range('J27:O27').Width,230).Chart
        bars.ChartType=57
        bs=bars.SeriesCollection().NewSeries(); bs.Name='Bradfordfaktor'
        bs.XValues='=Dashboard!$B$13:$B$22'; bs.Values='=Dashboard!$H$13:$H$22'
        bs.Format.Fill.ForeColor.RGB=teal
        bars.HasTitle=True; bars.ChartTitle.Text='Bradford der ausgewählten Top 10'
        bars.HasLegend=False; bars.Axes(1).ReversePlotOrder=True
        bars.Axes(2).MinimumScale=0
        bars.Axes(2).TickLabels.NumberFormat='0'
        dash.Range('B45:O47').Merge()
        dash.Range('B45').Value='Aktualisieren: Daten > Alle aktualisieren. Zeitraum: CURDATE() − 365 Tage bis gestern (DB-Serverdatum). Namen kommen zensiert aus vp_personal_u; Zensierung bei Bedarf im SQL-Ausdruck entfernen (siehe Hinweise).'
        dash.Range('B45').WrapText=True; dash.Range('B45').Font.Color=muted; dash.Range('B45').Font.Size=10
        data.Rows(1).Font.Bold=True; data.Columns.AutoFit()
        data.ListObjects('tblKrank').ListColumns('krankenquote').DataBodyRange.NumberFormatLocal=percent_format
        data.ListObjects('tblKrank').ListColumns('persnr').DataBodyRange.NumberFormat='@'
        data.ListObjects('tblKrank').ListColumns('name_platzhalter').Range.ColumnWidth=24
        for name in ('zeitraum_von','zeitraum_bis','stand'):
            data.ListObjects('tblKrank').ListColumns(name).DataBodyRange.NumberFormatLocal=date_format
        instructions=[
            ('Kennzahl','Definition / Bedienung'),
            ('Zeitraum','Dynamisch: datum >= CURDATE() - INTERVAL 365 DAY AND datum < CURDATE().'),
            ('Grundgesamtheit','Aktueller Personalstamm vp_personal_u; eg <> ZAK. Auch ausgeschiedene MA mit Beschäftigung im Fenster.'),
            ('Solltage','tbl_datum.arbeitstag = 1 innerhalb beginn / ende und Berichtszeitraum. Keine Teilzeitgewichtung; aktuelle Stammdaten.'),
            ('Krankentage',"vp_buchungen.anwesenheit IN ('Lfz','KG'); pro PersNr und Solltag maximal ein Tag, auch bei mehreren Schichten."),
            ('Krankheitsfälle','Heuristik: neueste Fehlzeit-Änderung je Krankentag; Löschungen und andere Codes überschreiben ältere Meldungen. Überlappende verbliebene Gültigkeitszeiträume zusammenfassen; angrenzende eigenständige Zeiträume getrennt zählen.'),
            ('Ohne Historie','Ein zusammenhängender Lauf nicht zugeordneter Krankentage = ein Ersatzfall. Wochenenden/Feiertage überbrücken; gesunde oder ungebuchte Solltage unterbrechen.'),
            ('Fensterrand','Fälle mit mindestens einem Krankentag im Fenster zählen einmal; nur Krankentage im Fenster gehen in Bradford ein.'),
            ('Bradfordfaktor','S² × D. S = Fallzahl inklusive Ersatzfälle, D = Krankentage an Solltagen. Beschreibende Kennzahl ohne Bewertungsschwellen.'),
            ('Sortierung','Dashboard-Auswahl nach Fällen, Tagen oder Bradford; vollständige Liste im Blatt Mitarbeiter filter- und sortierbar.'),
            ('Korrelation','Streudiagramm mit allen MA, ausgewählte Top 10 orange mit Rang aus der Tabelle. Pearson r über alle MA einschließlich Nullwerte; keine Kausalaussage.'),
            ('Aktualisierung','Daten > Alle aktualisieren. Dieselbe ODBC-Quelle und derselbe Treiber wie in Vorlage.xlsx; Zugang über lokal eingerichtete Excel-Anmeldedaten.'),
            ('Namen','name_platzhalter stammt aus vp_personal_u.name und wird bereits auf dem Server zensiert: LEFT(SHA2(p.`name`, 256), 12). Für echte Namen diesen Ausdruck durch p.`name` ersetzen; Alias name_platzhalter beibehalten, dann aktualisieren.'),
            ('Datenabdeckung','tage_ohne_buchung wird zur Plausibilisierung mitgeliefert; fehlende Buchungen senken den Solltage-Nenner nicht.'),
            ('Technik','Read-only CTE, keine Installation auf PROD. SQL-Quelle: reports/krankenquote_bradford.sql. Query Krankenquote lädt in tblKrank.'),
        ]
        notes.Range(f'A1:B{len(instructions)}').Value=tuple(instructions)
        notes.Columns('A').ColumnWidth=23; notes.Columns('B').ColumnWidth=110
        notes.Range(f'A1:B{len(instructions)}').WrapText=True
        notes.Rows(1).Interior.Color=navy; notes.Rows(1).Font.Color=color('FFFFFF')
        notes.Rows(1).Font.Bold=True; notes.Rows.AutoFit()
        for sheet in (dash,data,notes):
            sheet.Activate(); excel.ActiveWindow.DisplayGridlines=False
        data.Activate(); data.Range('D2').Select(); excel.ActiveWindow.FreezePanes=True
        dash.Activate(); dash.Range('A1').Select(); excel.ActiveWindow.Zoom=85
        dash.PageSetup.Orientation=2; dash.PageSetup.PaperSize=9
        dash.PageSetup.Zoom=False; dash.PageSetup.FitToPagesWide=1; dash.PageSetup.FitToPagesTall=1
        dash.PageSetup.PrintArea='$A$1:$O$47'
        excel.CalculateFull()
        workbook.SaveAs(str(output),51)
        if not output.is_file() or Path(workbook.FullName).resolve() != output:
            raise RuntimeError('Excel did not save the requested output file')
        print(f'Gespeichert: {output}; MA: {table.ListRows.Count}',flush=True)
        errors=[]
        for cell in dash.Range('A1:O47'):
            if cell.Text in ('#REF!','#VALUE!','#NAME?','#DIV/0!','#N/A'):
                errors.append(cell.Address)
        if errors:
            raise RuntimeError('Excel formula errors: '+','.join(errors))
        print('Formelpruefung erfolgreich.',flush=True)
    finally:
        workbook.Close(False)
        excel.Quit()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--template',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    build(args.template,args.output)

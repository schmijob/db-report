"""Formula-backed XY boxplots with a selectable Top-10 point series."""

def add_case_boxplot(workbook, dashboard, chart=None):
    try:
        helper = workbook.Worksheets('Diagrammdaten')
        helper.Cells.Clear()
    except Exception:
        helper = workbook.Worksheets.Add(After=workbook.Worksheets(workbook.Worksheets.Count))
        helper.Name = 'Diagrammdaten'
    # One group per possible number of cases in the rolling 365-day window.
    helper.Range('A1:G1').Value = (('Faelle','Anzahl','Minimum','Q1','Median','Q3','Maximum'),)
    stats=[]
    for count in range(366):
        row=count+2
        values=[count,f'=COUNTIF(tblKrank[krankheitsfaelle],A{row})']
        array=f'tblKrank[krankentage]/(tblKrank[krankheitsfaelle]=$A{row})'
        for function,argument in ((15,1),(17,1),(17,2),(17,3),(14,1)):
            values.append(f'=IFERROR(AGGREGATE({function},6,{array},{argument}),NA())')
        stats.append(tuple(values))
    helper.Range('A2:G367').Formula=tuple(stats)
    paths=[[],[],[]]
    for count in range(366):
        row=count+2
        box=[(-.27,'D'),(-.27,'F'),(.27,'F'),(.27,'D'),(-.27,'D'),None]
        median=[(-.27,'E'),(.27,'E'),None]
        whisker=[(0,'C'),(0,'D'),None,(0,'F'),(0,'G'),None,
                 (-.12,'C'),(.12,'C'),None,(-.12,'G'),(.12,'G'),None]
        for output,points in zip(paths,(box,median,whisker)):
            for point in points:
                if point is None:
                    output.append(('=NA()','=NA()'))
                else:
                    offset,field=point
                    output.append((f'=IF($B${row}>0,$A${row}+({offset}),NA())',
                                   f'=${field}${row}'))
    for column,values in zip(('I','L','O'),paths):
        index={'I':9,'L':12,'O':15}[column]
        helper.Range(helper.Cells(2,index),helper.Cells(len(values)+1,index+1)).Formula=tuple(values)
    workbook.Application.CalculateFull()
    if chart is None:
        chart=dashboard.ChartObjects().Add(dashboard.Range('A27').Left,dashboard.Range('A27').Top,
                                           dashboard.Range('A27:H27').Width,230).Chart
    while chart.SeriesCollection().Count:
        chart.SeriesCollection(1).Delete()
    chart.ChartType=75  # XY lines; separate paths form boxes, medians and whiskers.
    chart.PlotVisibleOnly=False
    chart.DisplayBlanksAs=1
    try:
        chart.DisplayNaAsBlank=True
    except Exception:
        pass
    for label,column,values,rgb,width in zip(
        ('Box (Q1–Q3)','Median','Whisker (Min–Max)'),('I','L','O'),paths,
        (0x867F00,0x432D10,0x867F00),(1.5,2.3,1.1)):
        index={'I':9,'L':12,'O':15}[column]
        series=chart.SeriesCollection().NewSeries()
        series.Name=label
        series.XValues=helper.Range(helper.Cells(2,index),helper.Cells(len(values)+1,index))
        series.Values=helper.Range(helper.Cells(2,index+1),helper.Cells(len(values)+1,index+1))
        series.MarkerStyle=-4142
        series.Format.Line.ForeColor.RGB=rgb
        series.Format.Line.Weight=width
    top=chart.SeriesCollection().NewSeries()
    top.Name='Top 10 (Rang)';top.ChartType=-4169
    top.XValues='=Dashboard!$D$13:$D$22';top.Values='=Dashboard!$E$13:$E$22'
    top.MarkerStyle=8;top.MarkerSize=7;top.Format.Line.Visible=0
    top.MarkerForegroundColor=0x238BED;top.MarkerBackgroundColor=0x238BED
    top.ApplyDataLabels()
    for i in range(1,11):
        top.Points(i).DataLabel.Formula=f'=Dashboard!$A${i+12}'
        top.Points(i).DataLabel.Font.Size=8
    chart.HasTitle=True;chart.ChartTitle.Text='Krankheitsfälle × Krankentage – Boxplot'
    chart.ChartTitle.Font.Size=12
    chart.Axes(1).HasTitle=True;chart.Axes(1).AxisTitle.Text='Krankheitsfälle'
    chart.Axes(2).HasTitle=True;chart.Axes(2).AxisTitle.Text='Krankentage (Arbeitstage)'
    chart.Axes(1).MinimumScale=0;chart.Axes(2).MinimumScale=0
    chart.Axes(1).MaximumScaleIsAuto=True;chart.Axes(2).MaximumScaleIsAuto=True
    chart.Axes(1).MajorUnit=2;chart.Axes(1).TickLabels.NumberFormat='0'
    chart.HasLegend=True;chart.Legend.Position=-4107;chart.Legend.Font.Size=8
    dashboard.Activate()
    helper.Visible=0
    return chart

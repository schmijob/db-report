"""Read-only SQL fixture checks using db-workbench; no database objects created."""
from pathlib import Path
from io import StringIO
import sys

sys.path.insert(0, str(next(p / 'db-workbench' for p in Path(__file__).resolve().parents
                          if (p / 'db-workbench/engine').is_dir())))
from engine.db_cli.cli import _executor
from engine.db_cli.client import PersistentMariaClient

ROOT = Path(__file__).resolve().parents[1]

def fixture_query():
    sql = (ROOT / 'reports/krankenquote_bradford.sql').read_text(encoding='utf-8')
    sql = sql[sql.index('WITH'):sql.rindex('SELECT CASE WHEN CURDATE() BETWEEN')]
    for source in ('vp_personal_u', 'vp_buchungen', 'tbl_datum',
                   'tbl_uebertrag_aenderungen_fehlzeiten', 'tbl_abwesenheitsgrund'):
        sql = sql.replace(source, 'f_' + source)
    def union(rows):
        return ' UNION ALL '.join('SELECT '+r for r in rows)
    people = union([f"{i} persnr, DATE('2026-11-02') beginn, DATE('2026-11-13') ende, 'EG' eg"
                    for i in range(1,11)])
    calendar = union([f"DATE('2026-11-{d:02}') datum, {int(d not in (7,8))} arbeitstag"
                      for d in range(2,14)])
    sick = {1:[2,3,4,5,6,9,10], 2:[2,3,4,5], 3:[2,3,6],
            4:[6,9], 5:[2,3], 6:[2,3], 7:[2,3,4,5], 8:[],
            9:[2,3,4,5], 10:[2,3]}
    bookings = union([f"{i} persnr, DATE('2026-11-{d:02}') datum, '{'Lfz' if d in days else 'anw'}' anwesenheit"
                      for i,days in sick.items() for d in range(2,14) if d not in (7,8)]
                     + ["1, DATE('2026-11-02'), 'Lfz'"])
    changes=[]
    def change(i,a,b,t=1,code='Lfz',deleted=False):
        changes.append(f"{i} persnr, DATE('2026-11-{a:02}') gueltig_von, DATE('2026-11-{b:02}') gueltig_bis, "
                       f"TIMESTAMP('2026-11-20 10:00:{t:02}') aenderungsdatum, '{code}' wert, "
                       f"'{('(Gelöscht)' if deleted else '')}' beschreibung, 'Fehlzeit' feld, "
                       "TIMESTAMP('2026-11-21') filedate")
    change(1,2,6); change(1,4,10,2)  # overlap => one
    change(2,2,3); change(2,4,5)  # adjacent separate certificates => two
    # 3: missing history => two islands; 4: weekend => one island
    change(5,2,3); change(5,2,3,2,deleted=True)  # deleted => fallback
    change(6,2,3); change(6,2,3,2,code='URL')  # replacement => fallback
    change(7,2,6); change(7,2,6,2,deleted=True); change(7,2,5,3) # shortening
    change(9,2,6); change(9,2,5,2); change(9,2,6,3,deleted=True) # delete older overlapping period only
    change(10,2,3); change(10,2,13,2,code='') # blank change must not erase sickness
    fixtures = ',\n'.join([
        f'f_vp_personal_u AS ({people})', f'f_tbl_datum AS ({calendar})',
        f'f_vp_buchungen AS ({bookings})',
        f'f_tbl_uebertrag_aenderungen_fehlzeiten AS ({union(changes)})',
        "f_tbl_abwesenheitsgrund AS (SELECT 'Lfz' kuerzel, 'Fehlzeit' feld, 'Lfz' anwesenheit UNION ALL SELECT 'URL','Fehlzeit','Urlaub')"])
    expected={1:(1,7,0),2:(2,4,0),3:(2,3,2),4:(1,2,1),5:(1,2,1),6:(1,2,1),7:(1,4,0),8:(0,0,0),9:(1,4,0),10:(1,2,0)}
    conditions=' OR '.join(f'(persnr={i} AND krankheitsfaelle={s} AND krankentage={d} AND faelle_ersatz={f} AND solltage=10 AND bradfordfaktor={s*s*d})'
                           for i,(s,d,f) in expected.items())
    return sql.replace('WITH\n','WITH\n'+fixtures+',\n',1)+f"SELECT IF(COUNT(*)=10 AND SUM({conditions})=10,'PASS','FAIL') AS fixture_ergebnis FROM ergebnis"

if __name__ == '__main__':
    output=StringIO()
    executor = _executor(output_format='tsv')
    executor.client_factory = PersistentMariaClient
    try:
        executor.run('prod', fixture_query(), output=output)
    finally:
        for client in executor.clients.values():
            client.close()
    result=output.getvalue()
    print(result)
    assert 'PASS' in result and 'FAIL' not in result, result

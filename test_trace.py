from engine import analyze,results,COLS
from streamlit.testing.v1 import AppTest
from io import StringIO
from pathlib import Path
import pandas as pd
d,a=analyze('transactions.csv')
assert len(d)==1000 and len(a)==205 and d.amount.sum()==52570190
assert results(d)==Path('results.csv').read_text()
assert d.risk_score.between(0,100).all() and d.reason.notna().all()
for text in ['bad\n1',','.join(COLS)+'\n',pd.read_csv('transactions.csv').iloc[[0,0]].to_csv(index=False)]:
    try: analyze(StringIO(text))
    except ValueError: continue
    raise AssertionError()
app=AppTest.from_file('app.py',default_timeout=30).run()
assert not app.exception
app.radio(key='nav').set_value('Граф переводов').run()
app.selectbox[0].select('ACC0144').run()
assert not app.exception
print('OK')
for page in ['Связанные группы','Ассистент','Все данные']:
    app.radio(key='nav').set_value(page).run()
    assert not app.exception
from graph import neighborhood,report,player,groups
edges=neighborhood(d[d.risk_score>=70],'ACC0223',2)
scores=dict(zip(a.account,a.risk_score))
assert len(edges)==7 and player(edges,scores,'ACC0223').count('class="wire"')==7
assert report('ACC0223',edges,scores).startswith(b'%PDF')
assert len(groups(edges))==1
print('All checks passed')

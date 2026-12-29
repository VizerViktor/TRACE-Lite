import streamlit as st
import pandas as pd
import hashlib,json,urllib.request,re
from io import BytesIO
from graph import groups,neighborhood,player,report
from engine import analyze,results

st.set_page_config(page_title='TRACE Lite',layout='wide',initial_sidebar_state='expanded')
st.markdown("""<style>
.stApp{background:#080f1d;color:#ecf4ff}
header[data-testid=stHeader]{background:transparent}
.block-container{padding-top:3.2rem;max-width:1550px}
section[data-testid=stSidebar]{background:#0c1729;border-right:1px solid #21304a}
[data-testid=stMetric]{background:linear-gradient(120deg,#13263c,#101d31);border:1px solid #233850;border-radius:15px;padding:15px}
[data-testid=stMetricValue]{font-size:clamp(19px,1.95vw,33px);font-weight:650;letter-spacing:-.03em}
[data-testid=stMetricLabel]{color:#9cafc6}
h1,h2,h3{letter-spacing:-.035em}
.kicker{color:#35dfcb;font:bold 11px monospace;letter-spacing:2px}
</style>""",unsafe_allow_html=True)

@st.cache_data(show_spinner=False)
def compute(data):
    return analyze(BytesIO(data))

def money(v):
    return f'{v:,}'.replace(',',' ')+' ₸'

with st.sidebar:
    st.markdown('<div style="font:bold 28px Arial;margin-bottom:24px"><span style="color:#37e1c8">◈</span> TRACE <span style="color:#37e1c8">Lite</span></div>',unsafe_allow_html=True)
    page=st.radio('Раздел',['Обзор','Граф переводов','Связанные группы','Ассистент','Все данные'],key='nav',label_visibility='collapsed')
    st.divider()
    file=st.file_uploader('Загрузить учебный CSV',type='csv')
    st.caption('Только вымышленные данные')
data=file.getvalue() if file else open('transactions.csv','rb').read()
key=hashlib.sha256(data).hexdigest()[:16]
try:
    d,a=compute(data)
except (ValueError,OSError,OverflowError) as e:
    st.error('Проверьте CSV, формат дат и колонки. '+str(e))
    st.stop()
high=d[d.risk_score>=70].sort_values('risk_score',ascending=False,kind='stable')
scores=dict(zip(a.account,a.risk_score))
clusters=groups(high)
with st.sidebar:
    st.download_button('↓  Скачать results.csv',results(d),'results.csv','text/csv',width='stretch')
    st.caption('🔴 70–100 высокий   •   🟠 40–69 средний\n\n🟢 0–39 низкий')
    st.caption('Оценка помогает выбрать операции для проверки. Решение принимает аналитик.')
st.markdown(f'<div class="kicker">TRACE LITE &nbsp; / &nbsp; {d.time.min():%d.%m.%Y} — {d.time.max():%d.%m.%Y}</div>',unsafe_allow_html=True)
st.title('Обзор операций' if page=='Обзор' else page)
def show(table):
    st.dataframe(table.rename(columns=dict(id='ID',time='Время',src='Откуда',dst='Куда',amount='Сумма ₸',risk_score='Риск',level='Уровень',reason='Объяснение',account='Счёт',city='Город',age='Возраст, дней',channel='Канал')),hide_index=True)
def metrics(items):
    for col,(label,value) in zip(st.columns(len(items)),items): col.metric(label,value)

def inspect(edges,center):
    if edges.empty:
        st.info('Связей нет. Отключите фильтр высокого риска.')
        return
    st.iframe(player(edges,scores,center),height=490)
    left,right=st.columns(2)
    left.download_button('↓  Отчёт PDF',report(center,edges,scores),'TRACE-'+center+'.pdf','application/pdf')
    right.download_button('↓  Таблица графа',edges.to_csv(index=False),'network.csv','text/csv')
    show(edges[['time','id','src','dst','amount','risk_score','reason']])

if page=='Обзор':
    metrics([('Операции',len(d)),('Счета',len(a)),('Оборот',money(d.amount.sum())),('Высокий риск',len(high))])
    left,right=st.columns([2,1])
    with left:
        st.subheader('Переводы по дням')
        days=d.groupby([d.time.dt.normalize(),'level'],observed=True).size().unstack(fill_value=0)
        days.index.name='Дата'
        days=days.reindex(columns=['Высокий','Низкий','Средний'],fill_value=0)
        st.bar_chart(days,color=['#ff637d','#35dfcb','#ffc271'],height=235)
    with right:
        st.subheader('Уровни риска')
        for lvl in ['Высокий','Средний','Низкий']:
            n=int((d.level==lvl).sum())
            st.write(f'{lvl}  ·  **{n}**  ({n/len(d):.1%})')
            st.progress(n/len(d))
    st.subheader('Приоритет проверки')
    if not high.empty:
        selected=st.selectbox('Операция',list(high.id))
        row=high[high.id==selected].iloc[0]
        st.session_state[key+'focus']=row.dst
        st.info(f'{row.risk_score}/100   ·   {row.src} → {row.dst}   ·   {money(row.amount)}  —  {row.reason}')
        review=st.session_state.setdefault(key+'review',set())
        if st.checkbox('Отметить для проверки',selected in review,key=key+selected): review.add(selected)
        else: review.discard(selected)
        st.caption('В списке проверки — '+(', '.join(sorted(review)) or 'пока пусто'))
    show(high[['id','risk_score','reason','src','dst','amount','time']])
elif page=='Связанные группы':
    st.caption('Компоненты связности по операциям от 70 баллов. Одна связь может объединить независимые события. Группа не доказывает сговор.')
    if not clusters: st.info('Группы не найдены.')
    else:
        idx=st.selectbox('Группа',list(range(len(clusters))),format_func=lambda i:f'Группа {i+1:02}  ·  {len(clusters[i])} счетов  ·  {min(clusters[i])}')
        subset=high[high.src.isin(clusters[idx])].sort_values('time')
        metrics([('Группы всего',len(clusters)),('Переводы группы',len(subset)),('Оборот группы',money(subset.amount.sum()))])
        inspect(subset,subset.iloc[0].src)
elif page=='Все данные':
    term=st.text_input('Поиск по номеру операции или счёту').strip()
    mask=lambda col:col.str.contains(term,case=False,regex=False)
    show(d[mask(d.id)|mask(d.src)|mask(d.dst)])
    st.subheader('Счета')
    st.caption('Риск счёта равен максимальной оценке связанного перевода. В выборку может попасть пострадавший.')
    show(a[mask(a.account)])
else:
    focus=st.session_state.get(key+'focus',high.iloc[0].dst if len(high) else a.iloc[0].account)
    opts=list(scores)
    name=st.selectbox('Центр графа' if page=='Граф переводов' else 'Счёт',opts,index=opts.index(focus))
    if page=='Граф переводов':
        left,right=st.columns(2)
        depth=left.radio('Шаги',[1,2],index=1,horizontal=True)
        only=right.toggle('Только высокий риск',value=bool(len(high)))
        inspect(neighborhood(high if only else d,name,depth),name)
    else:
        case=d[(d.src==name)|(d.dst==name)].sort_values('risk_score',ascending=False)
        metrics([('Риск счёта',f'{scores[name]}/100'),('Получено',money(case[case.dst==name].amount.sum())),('Отправлено',money(case[case.src==name].amount.sum()))])
        st.subheader('Автоматическая справка по правилам')
        st.write(f'Связанных операций — {len(case)}. Высокий риск у {sum(case.risk_score>=70)}. Начните с проверки основания платежа и связей с соседними счетами.')
        for x in case.head(3).itertuples(): st.write(f'**{x.id}** · {x.risk_score}/100 · {x.reason}')
        with st.expander('Черновик ИИ • локальный Ollama'):
            model=st.text_input('Имя установленной модели','qwen2.5:3b')
            st.caption('На localhost передаются оценки, номера учебных операций и причины с заменой номеров счетов.')
            if st.button('Подготовить черновик'):
                facts=[]
                for x in case.head(5).itertuples():
                    if not re.fullmatch('T[0-9]+',x.id): continue
                    reason=x.reason
                    for account in sorted(scores,key=len,reverse=True): reason=reason.replace(account,'[счёт]')
                    facts.append([x.id,int(x.risk_score),reason])
                body={'model':model,'stream':False,'prompt':'На русском составь краткий черновик аналитика. Укажи ID операций. Только факты из списка, без обвинений. '+json.dumps(facts,ensure_ascii=False)}
                try:
                    if not facts: raise ValueError()
                    with urllib.request.urlopen('http://127.0.0.1:11434/api/generate',json.dumps(body).encode(),timeout=90) as resp:
                        st.text('Черновик ИИ. Проверьте выводы.\n'+json.load(resp)['response'])
                except (OSError,ValueError,KeyError): st.warning('Проверьте локальный Ollama, модель и формат ID вида T000001. Справка по правилам доступна выше.')

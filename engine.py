import pandas as pd
from collections import defaultdict

COLS = 'transaction_id timestamp sender_account receiver_account amount channel city sender_account_age_days'.split()

def analyze(file):
    d=pd.read_csv(file,dtype=str)
    missing=set(COLS)-set(d)
    if missing: raise ValueError('Нет колонок '+', '.join(sorted(missing)))
    d=d[COLS].apply(lambda x:x.str.strip())
    if d.empty or d.isna().any().any() or d.eq('').any().any() or not d.transaction_id.is_unique:
        raise ValueError('Пустые поля, пустой файл или повтор ID')
    d.columns='id time src dst amount channel city age'.split()
    d.time=pd.to_datetime(d.time,format='%Y-%m-%d %H:%M:%S')
    for c in ['amount','age']:
        d[c]=pd.to_numeric(d[c])
        if not d[c].between(0,1e15).all(): raise ValueError('Некорректное число')
    if (d.amount<=0).any() or (d.age%1!=0).any(): raise ValueError('Проверьте суммы и возраст')
    rows=list(d.sort_values('time').itertuples())
    out,inc=defaultdict(list),defaultdict(list)
    flags=defaultdict(list)
    for x in rows:
        out[x.src].append(x)
        inc[x.dst].append(x)

    def mark(group,score,reason):
        for x in group: flags[x.id].append((score,reason))

    def after(x,minutes):
        return [y for y in out[x.dst] if 0<(y.time-x.time).total_seconds()<=60*minutes]

    def walk(path):
        first,last=path[0],path[-1]
        for y in after(last,360):
            if (y.time-first.time).total_seconds()>28800 or not .90*last.amount<=y.amount<=last.amount: continue
            route=path+[y]
            if y.dst==first.src and len(route)>=3:
                mark(route,96,f'Возврат на {first.src} через {len(route)-1} посредников за 8 ч или быстрее')
            elif len(route)<4 and y.dst not in [z.src for z in route]:
                walk(route)

    for x in rows:
        if x.time.hour<6: mark([x],18,'Ночной перевод в '+x.time.strftime('%H:%M'))
        if x.amount>=100000: mark([x],46,f'Крупная сумма {x.amount:g} ₸')
        if x.age<=30: mark([x],15,f'Счёту отправителя {x.age:g} дн.')
        batch=[y for y in out[x.src] if 0<=(y.time-x.time).total_seconds()<=21600]
        fast=[y for y in batch if (y.time-x.time).total_seconds()<=1800]
        if len(set(y.dst for y in fast))>=4:
            night=all(y.time.hour<6 for y in fast)
            mark(fast,82 if night else 48,('Ночью' if night else 'В серии')+f' {len(fast)} переводов за полчаса разным получателям или с повторами')
        for cap in [50000,100000]:
            near=[y for y in batch if y.dst==x.dst and .98*cap<=y.amount<cap]
            if len(near)>=3: mark(near,85,f'{len(near)} переводов одному получателю чуть ниже {cap} ₸ за 6 ч или быстрее')
        if x.amount<50000: continue
        walk([x])
        for y in after(x,60):
            if .90*x.amount<=y.amount<=x.amount and x.src!=y.dst:
                mark([x,y],91 if y.age<=45 else 60,f'{x.dst} переслал {y.amount/x.amount:.0%} за {(y.time-x.time).total_seconds()/60:.0f} мин ({x.id} → {y.id})')
        pool=[y for y in inc[x.src] if 0<(x.time-y.time).total_seconds()<=36*3600]
        if len(set(y.src for y in pool))>=6 and .85*sum(y.amount for y in pool)<=x.amount<=sum(y.amount for y in pool):
            mark(pool+[x],89,f'{x.src} собрал деньги от {len(set(y.src for y in pool))} отправителей за 36 ч и вывел ≥85% ({x.id})')
        branches=after(x,60)
        if len(set(y.dst for y in branches))>=3 and .9*x.amount<=sum(y.amount for y in branches)<=x.amount:
            hubs=defaultdict(dict)
            for y in branches:
                for z in after(y,60):
                    if .9*y.amount<=z.amount<=y.amount:
                        hubs[z.dst][y.dst]=(y,z)
            for hub,pairs in hubs.items():
                if len(pairs)>=3 and sum(z.amount for y,z in pairs.values())>=.8*x.amount:
                    mark([x]+[v for pair in pairs.values() for v in pair],99,f'{x.id} разделён на ветки, {len(pairs)} сошлись на {hub} за два часа или быстрее')

    best=[sorted(set(flags[k]),reverse=True) or [(5,'По правилам признаков риска нет')] for k in d.id]
    d['risk_score']=[b[0][0] for b in best]
    d['reason']=[' · '.join(r for _,r in b[:3]) for b in best]
    accounts=[]
    for name in sorted(set(out)|set(inc)):
        part=d[(d.src==name)|(d.dst==name)]
        top=part.loc[part.risk_score.idxmax()]
        accounts.append((name,top.risk_score,f'Максимум по связанной операции {top.id} · {top.reason.split(" · ")[0]}'))
    a=pd.DataFrame(accounts,columns=['account','risk_score','reason'])
    for table in [d,a]:
        table['level']=pd.cut(table.risk_score,[-1,39,69,100],labels=['Низкий','Средний','Высокий'])
    return d,a.sort_values('risk_score',ascending=False)

def results(d):
    return d[['id','risk_score']].rename(columns={'id':'transaction_id'}).to_csv(index=False)

if __name__=='__main__':
    d,a=analyze('transactions.csv')
    open('results.csv','w').write(results(d))
    print(d.risk_score.value_counts(),a.level.value_counts())
    print(d[d.risk_score>=70].groupby('risk_score').amount.sum())

"""data.go.kr 파일 데이터를 포털의 다운로드 버튼과 같은 경로로 내려받고 메타데이터를 기록한다.
사용: python tools/fetch_datagokr_file.py 15138735 data/raw/15138735
"""
import re,sys,json,urllib.request,os,datetime
UA={'User-Agent':'Mozilla/5.0'}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read()
pk,out=sys.argv[1],sys.argv[2]
os.makedirs(out,exist_ok=True)
page=get(f'https://www.data.go.kr/data/{pk}/fileData.do').decode('utf-8','ignore')

calls=set(re.findall(r"fn_fileDataDown\('(\d+)',\s*'(uddi:[^']+)',\s*'[^']*',\s*'(\d+)'",page))
meta=[]
for p,u,sn in calls:
    j=json.loads(get(f'https://www.data.go.kr/tcs/dss/selectFileDataDownload.do?publicDataPk={p}&publicDataDetailPk={u}&fileDetailSn={sn}'))
    a=j['atchFileId'];i=j['dataSetFileDetailInfo']
    b=get(f'https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId={a}&fileDetailSn={sn}&dataNm=x')
    fn=f'{out}/{pk}_{sn}.{(i.get("fileExtsn") or "csv").lower()}'
    open(fn,'wb').write(b)
    m=dict(pk=p,uddi=u,fileDetailSn=sn,atchFileId=a,dataNm=None,stdrDe=i.get('stdrDe'),updtDt=i.get('updtDt'),registDt=i.get('registDt'),nextRegist=i.get('nextRegistPrarnde'),rows_meta=i.get('atchFileCo'),bytes=len(b),file=os.path.basename(fn),downloaded_at=datetime.datetime.now().isoformat(timespec='seconds'))
    meta.append(m)
json.dump(meta,open(f'{out}/meta.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print(json.dumps(meta,ensure_ascii=False,indent=1))

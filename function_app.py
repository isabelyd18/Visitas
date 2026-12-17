import os, re, time, json
from datetime import date
import requests, jwt
from jwt import PyJWKClient
import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)
FIELDS = ['go','data_inicio','data_fim','tipo','status_execucao','horario_inicio','horario_fim','local','lider','agenda','modalidade','observacoes']
TABLE = 're_cartg.tb_canais_agenda'

def setting(name):
    value = os.getenv(name, '').strip()
    if not value: raise RuntimeError('Configuracao ausente: ' + name)
    return value

def cors():
    return {'Access-Control-Allow-Origin': setting('FRONTEND_ORIGIN'), 'Access-Control-Allow-Headers':'Authorization, Content-Type', 'Access-Control-Allow-Methods':'GET,POST,PUT,DELETE,OPTIONS', 'Vary':'Origin'}

def response(data, status=200):
    return func.HttpResponse(json.dumps(data,ensure_ascii=False,default=str),status_code=status,mimetype='application/json',headers=cors())

def principal(req):
    auth=req.headers.get('Authorization','')
    if not auth.startswith('Bearer '): raise PermissionError('Login corporativo obrigatorio')
    tenant=setting('ENTRA_TENANT_ID'); audience=setting('ENTRA_API_AUDIENCE')
    jwks=PyJWKClient(f'https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys')
    token=auth[7:]
    key=jwks.get_signing_key_from_jwt(token).key
    claims=jwt.decode(token,key,algorithms=['RS256'],audience=audience,issuer=f'https://login.microsoftonline.com/{tenant}/v2.0')
    oid=claims.get('oid')
    if not oid: raise PermissionError('Identidade nao identificada')
    # Restricao por objeto do usuario, configurada no backend. Nunca confiar no GO vindo do navegador.
    managers=set(x.strip().lower() for x in os.getenv('MANAGER_OIDS','').split(',') if x.strip())
    go_map=json.loads(setting('USER_GO_MAP_JSON'))
    if oid.lower() in managers: return {'manager':True,'go':None}
    go=go_map.get(oid) or go_map.get(oid.lower())
    if not go: raise PermissionError('Usuario sem GO autorizado')
    return {'manager':False,'go':go}

def access_token():
    host=setting('DATABRICKS_HOST').rstrip('/')
    r=requests.post(host+'/oidc/v1/token',auth=(setting('DATABRICKS_CLIENT_ID'),setting('DATABRICKS_CLIENT_SECRET')),data={'grant_type':'client_credentials','scope':'all-apis'},timeout=20)
    r.raise_for_status();return r.json()['access_token']

def execute(sql, params=None):
    host=setting('DATABRICKS_HOST').rstrip('/')
    headers={'Authorization':'Bearer '+access_token(),'Content-Type':'application/json'}
    payload={'warehouse_id':setting('DATABRICKS_WAREHOUSE_ID'),'statement':sql,'wait_timeout':'30s','disposition':'INLINE','format':'JSON_ARRAY','row_limit':500}
    if params: payload['parameters']=[{'name':k,'value':str(v),'type':t} for k,v,t in params]
    r=requests.post(host+'/api/2.0/sql/statements',headers=headers,json=payload,timeout=45);r.raise_for_status();data=r.json()
    for _ in range(30):
        state=data.get('status',{}).get('state')
        if state=='SUCCEEDED':break
        if state in ('FAILED','CANCELED','CLOSED'):raise RuntimeError('Databricks: '+str(data.get('status',{}).get('error',state)))
        time.sleep(1)
        r=requests.get(host+'/api/2.0/sql/statements/'+data['statement_id'],headers=headers,timeout=20);r.raise_for_status();data=r.json()
    else: raise TimeoutError('Consulta demorou mais que o esperado')
    columns=[c['name'] for c in data.get('manifest',{}).get('schema',{}).get('columns',[])]
    rows=data.get('result',{}).get('data_array',[])
    # Para mais de 500 registros, implementar paginacao de chunks e filtros no servidor.
    return [dict(zip(columns,row)) for row in rows]

def param(name,value,typ='STRING'):return (name,value,typ)

def validate(body):
    if not isinstance(body,dict):raise ValueError('JSON invalido')
    result={}
    for field in FIELDS:
        val=body.get(field)
        if val is None or val=='':result[field]=None;continue
        if not isinstance(val,str) or len(val)>2000:raise ValueError('Campo invalido: '+field)
        result[field]=val.strip()
    for field in ('go','data_inicio','data_fim','tipo','status_execucao','horario_inicio','horario_fim'):
        if not result[field]:raise ValueError('Campo obrigatorio: '+field)
    for field in ('data_inicio','data_fim'):date.fromisoformat(result[field])
    if result['data_fim']<result['data_inicio']:raise ValueError('Data fim anterior a data inicio')
    for field in ('horario_inicio','horario_fim'):
        if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',result[field]):raise ValueError('Horario deve ser HH:MM')
    if result['status_execucao'] not in ('Planejado','Cancelado','Executado'):raise ValueError('Status invalido')
    return result

@app.route(route='agendas',methods=['GET','POST','OPTIONS'])
def agendas(req:func.HttpRequest)->func.HttpResponse:
    return dispatch(req,None)

@app.route(route='agendas/{id}',methods=['PUT','DELETE','OPTIONS'])
def agenda_by_id(req:func.HttpRequest)->func.HttpResponse:
    return dispatch(req,req.route_params.get('id'))

def dispatch(req, record_id):
    try:
        if req.method=='OPTIONS':return func.HttpResponse('',status_code=204,headers=cors())
        user=principal(req)
        if record_id is not None and (not record_id.isdigit() or int(record_id)<1):raise ValueError('ID invalido')
        idparam=[param('id',int(record_id),'BIGINT')] if record_id else []
        if req.method=='GET':
            where='' if user['manager'] else ' WHERE go = :go'
            args=[] if user['manager'] else [param('go',user['go'])]
            return response(execute(f'SELECT id,{",".join(FIELDS)} FROM {TABLE}{where} ORDER BY data_inicio DESC, id DESC LIMIT 500',args))
        if req.method=='DELETE':
            where='id = :id' + ('' if user['manager'] else ' AND go = :authorized_go')
            args=idparam+([] if user['manager'] else [param('authorized_go',user['go'])])
            execute(f'DELETE FROM {TABLE} WHERE {where}',args)
            return response({'ok':True})
        body=validate(req.get_json())
        if not user['manager'] and body['go']!=user['go']:raise PermissionError('GO nao autorizado')
        args=[param(k,body[k], 'DATE' if k in ('data_inicio','data_fim') else 'STRING') for k in FIELDS if body[k] is not None]
        if req.method=='POST':
            keys=[k for k in FIELDS if body[k] is not None]
            execute(f'INSERT INTO {TABLE} ({",".join(keys)}) VALUES ({",".join(":"+k for k in keys)})',args)
            return response({'ok':True},201)
        if req.method=='PUT':
            keys=[k for k in FIELDS if body[k] is not None]
            # NULL nos campos opcionais: inclui todos com tipo explicito
            args=[param(k,body[k] if body[k] is not None else '', 'DATE' if k in ('data_inicio','data_fim') else 'STRING') for k in FIELDS]
            set_sql=','.join(f'{k} = :{k}' for k in FIELDS)
            where='id = :id'+('' if user['manager'] else ' AND go = :authorized_go')
            args+=idparam+([] if user['manager'] else [param('authorized_go',user['go'])])
            execute(f'UPDATE {TABLE} SET {set_sql} WHERE {where}',args)
            return response({'ok':True})
        return response({'erro':'Metodo nao permitido'},405)
    except PermissionError as e:return response({'erro':str(e)},403)
    except (ValueError,KeyError) as e:return response({'erro':str(e)},400)
    except Exception as e:
        import logging
        logging.exception('Falha na API')
        return response({'erro':'Falha no servidor. Consulte os logs do Azure Functions.'},500)

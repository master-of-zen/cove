import os, pathlib, requests, hashlib, json
B=pathlib.Path(os.environ['B'])
url='http://127.0.0.1:1337/api/'
def login(role):
 r=requests.post(url+'login',json=dict(role=role,password=(B/'private'/(role+'.txt')).read_text().strip()))
 assert r.ok,r
 s=requests.Session()
 s.headers['Authorization']='Bearer '+r.json()['token']
 return s
if __name__=='__main__':
 assert requests.get(url+'status').status_code==401
 a=login('admin');v=login('viewer')
 assert a.get(url+'status').ok
 assert v.post(url+'admin/password',json={}).status_code==403
 assert v.post(url+'logout').ok and v.get(url+'status').status_code==401
 print('Authentication and revocation OK')

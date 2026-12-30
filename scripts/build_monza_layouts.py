import json, math
import numpy as np
W=json.load(open('assets/longform/osm_monza.json'))
race={w['id']:w for w in W if w['tags'].get('highway')=='raceway'}
CL=math.cos(math.radians(45.62))
def m(p): return np.array([p[0]*CL*111320, p[1]*110540])
def L(pts): pts=np.array([m(p) for p in pts]); return float(np.linalg.norm(np.diff(pts,axis=0),axis=1).sum())
def chain(ids):
    out=[]
    for k,i in enumerate(ids):
        g=list(map(tuple,race[i]['geom']))
        if out:
            if math.dist(out[-1],g[0])>math.dist(out[-1],g[-1]): g=g[::-1]
            out+=g[1:]
        elif len(ids)>1:
            g2=race[ids[1]]['geom']
            if min(math.dist(g[0],g2[0]),math.dist(g[0],g2[-1]))<min(math.dist(g[-1],g2[0]),math.dist(g[-1],g2[-1])): g=g[::-1]
            out+=g
        else:
            out+=g
    return out
def bez(a,c,b,n=14):
    a,c,b=map(np.array,(a,c,b)); t=np.linspace(0,1,n)[:,None]
    return [tuple(x) for x in ((1-t)**2*a+2*(1-t)*t*c+t**2*b)]
def line(a,b,n=6):
    return [tuple(np.array(a)+(np.array(b)-np.array(a))*t) for t in np.linspace(0,1,n)]
def ext(p,q,k):  # punct pe prelungirea p->q
    return tuple(np.array(q)+(np.array(q)-np.array(p))*k)
def cut_at_lat(seq,lat):
    out=[]
    for a,b in zip(seq[:-1],seq[1:]):
        out.append(a)
        if (a[1]-lat)*(b[1]-lat)<=0 and a[1]!=b[1]:
            t=(lat-a[1])/(b[1]-a[1]); out.append((a[0]+(b[0]-a[0])*t,lat)); return out
    return out
R={}
R['today']=chain([19842206,179968242,179968264,179968220,179968262,179968245,179968263,179968229,179968251,179968230,179968252,179968228,1443867792,1443867793,179968254,179968226,179968249,179968239,179968257,179968234])
oval=chain([1313097098,19982933,725687995,725687994,34404729,34404730,231256008,231256009,34404638,19983025,1313098146,1313098145])
R['oval']=oval+[oval[0]]
# --- traseul rutier fără șicane (1955–1971)
st=chain([19842206]); bi=chain([179968220,179968262]); ro_in=bi[-1]
g245=race[179968245]['geom']; ro=chain([179968263,179968229,179968251,179968230,179968252,179968228,1443867792,1443867793,179968254])
vial_a=ro[-1]; asc=chain([179968257]); par=chain([179968234])
# orientări
if math.dist(st[-1],bi[0])>math.dist(st[-1],bi[-1]): pass
def orient(seq,start):
    return seq if math.dist(seq[0],start)<math.dist(seq[-1],start) else seq[::-1]
st=orient(st,(9.2807694,45.616193)); bi=orient(bi,st[-1]); ro=orient(ro,bi[-1]); asc=orient(asc,(9.2849918,45.6209513)); par=orient(par,asc[-1])
roggia_free=line(bi[-1],ro[0],4)
def isect(p1,p2,p3,p4):
    p1,p2,p3,p4=map(np.array,(p1,p2,p3,p4)); d1=p2-p1; d2=p4-p3
    A=np.array([d1,-d2]).T; t=np.linalg.solve(A,p3-p1); return tuple(p1+d1*t[0])
k=4
while math.dist(ro[-1-k],ro[-1])<0.0004 and k<len(ro)-1: k+=1
vc=isect(ro[-1-k],ro[-1],asc[min(6,len(asc)-1)],asc[0])
vialone=bez(ro[-1], vc, asc[0], 18)
road55=st+line(st[-1],bi[0],5)[1:]+bi[1:]+roggia_free[1:]+ro[1:]+vialone[1:]+asc[1:]+par[1:]
R['road55']=road55
# --- 1922: rutier cu „curvette” (două ace de păr pavate cu porfir) în loc de Parabolica
CUT22=45.6140
asc22=cut_at_lat(asc,CUT22)
a_end=asc22[-1]
s0=(a_end[0],a_end[1]-0.0010); s1=(9.28040,a_end[1]-0.0010); 
curv=bez(a_end,(a_end[0]+0.00005,s0[1]-0.0002),(a_end[0]-0.0006,s0[1]),8)+line((a_end[0]-0.0006,s0[1]),(s1[0]+0.0004,s1[1]),4)[1:]+bez((s1[0]+0.0004,s1[1]),(s1[0]-0.0002,s1[1]-0.0001),(s1[0],s1[1]+0.0006),8)[1:]+line((s1[0],s1[1]+0.0006),(st[0][0],s1[1]+0.0006+0.0001),3)[1:]
road22=st+line(st[-1],bi[0],5)[1:]+bi[1:]+roggia_free[1:]+ro[1:]+vialone[1:]+asc22[1:]+curv[1:]
R['road22']=road22
o22=[(x,y-0.00110 if y<45.6140 else y) for x,y in oval]
R['oval22']=o22+[o22[0]]
# --- 1935 Florio: rutier până la 45.6164 pe dreapta centrală, legătură spre est, dreapta est a ovalului, curba sud, linia de start
north=st+line(st[-1],bi[0],5)[1:]+bi[1:]+roggia_free[1:]+ro[1:]+vialone[1:]+asc[1:]
LINK=45.6164
nn=len(north)-len(asc)
fl=north[:nn]+cut_at_lat(north[nn:],LINK)
# ovalul: găsim indicele dreptei est la LINK și curba sud până la linia de start
east=chain([231256008]); east=orient(east,(9.2901987,45.6222622))
e_cut=None
for a,b in zip(east[:-1],east[1:]):
    if (a[1]-LINK)*(b[1]-LINK)<=0: t=(LINK-a[1])/(b[1]-a[1]); e_cut=(a[0]+(b[0]-a[0])*t,LINK)
sud=chain([231256009,34404638,19983025,1313098146,1313098145]); sud=orient(sud,(9.2886494,45.6130426))
east_part=[e_cut]+[p for p in east if p[1]<LINK]
florio=fl+line(fl[-1],e_cut,6)[1:]+east_part[1:]+sud[1:]+line(sud[-1],st[0],4)[1:]
R['florio35']=florio
# --- 1934: circuit scurt: dreapta de start (două benzi + ac de păr), curba sud, dreapta est, legătura Florio, porțiunea centrală, înapoi
HP=45.6218
laneA=[p for p in [(9.28145,HP)]]+line((9.28145,HP),st[0],8)[1:]
lane_off=-0.00022
back=[p for p in north if p[1]<=LINK+1e-9 and p in asc]  # porțiunea centrală
cen=line((fl[-1][0],LINK),(asc[-1][0],asc[-1][1]+0.0002),6)
turn=bez(cen[-1],(asc[-1][0]+0.0001,asc[-1][1]-0.0009),(st[0][0]+lane_off+0.0003,asc[-1][1]-0.0006),10)
laneB=line(turn[-1],(9.28145+lane_off,HP),10)
hair=bez(laneB[-1],(9.28145+lane_off/2,HP+0.0006),(9.28145,HP),8)
short34=laneA+sud_dummy if False else None
s34=laneA+line(st[0],sud[0],3)[1:]
# curba sud parcursă invers față de 1935 (de la linia de start spre est), apoi dreapta est spre nord până la LINK
sud_rev=sud[::-1]; east_up=east_part[::-1]
s34=laneA+line(st[0],sud_rev[0],3)[1:]+sud_rev[1:]+east_up[1:]+line(e_cut,(fl[-1][0],LINK),6)[1:]+cen[1:]+turn[1:]+laneB[1:]+hair[1:]
R['short34']=s34
# --- 1938–1954: 6,3 km: dreapta centrală prelungită spre sud, „curva sud” cu două viraje
c_end=(asc[-1][0]-0.0001,45.6104)
cs=line(asc[-1],c_end,6)+bez(c_end,(c_end[0]-0.0001,45.6090),(c_end[0]-0.0012,45.6092),8)[1:]+bez((c_end[0]-0.0012,45.6092),(st[0][0]-0.0001,45.6092),(st[0][0]-0.00005,45.6112),8)[1:]+line((st[0][0]-0.00005,45.6118),st[0],5)[1:]
R['gp38']=north+cs[1:]
# 1972–1975: șicanele Rettifilo și Ascari, fără Roggia
today=R['today']
i0=min(range(len(today)),key=lambda i: math.dist(today[i],bi[-1])); i1=min(range(len(today)),key=lambda i: math.dist(today[i],ro[0]))
R['c72']=today[:i0+1]+line(today[i0],today[i1],4)[1:-1]+today[i1:]
for k,v in R.items(): print(k, round(L(v)), len(v))
json.dump({k:[list(map(float,p)) for p in v] for k,v in R.items()},open('assets/longform/monza_layouts.json','w'))

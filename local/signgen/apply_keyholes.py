import pickle, numpy as np
from shapely.geometry import Point, box
from shapely.ops import unary_union
bases2, tabs, fp = pickle.load(open('joints.pkl','rb'))
kh = pickle.load(open('keyholes.pkl','rb'))
def keyhole(x,y,dh,ws,ls):
    return Point(x,y).buffer(dh/2,64).union(box(x-ws/2,y,x+ws/2,y+ls).union(Point(x,y+ls).buffer(ws/2,32)))
allb = unary_union(list(bases2.values())); x0,y0,x1,y1 = allb.bounds
rows, holes = [], []
for g,(pr,picks) in sorted(kh.items()):
    for (x,y) in picks:
        k = keyhole(x,y,*pr)
        host = [t for t in bases2 if bases2[t].contains(k)]
        assert len(host)==1, (g,x,y,host)
        bases2[host[0]] = bases2[host[0]].difference(k)
        rows.append((x-x0, y+pr[2]-y0, g)); holes.append((g,x,y,pr))
        print('rupa u', host[0], round(x,1), round(y,1))
pickle.dump((bases2,tabs,fp), open('joints.pkl','wb'))
pickle.dump((rows,(x0,y0,x1,y1),holes), open('screws.pkl','wb'))
print('bbox', round(x0,1), round(y0,1), round(x1,1), round(y1,1))

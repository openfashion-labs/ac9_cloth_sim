# SPDX-License-Identifier: GPL-3.0-or-later
"""Editable parallel curves with ordered, tangent-constrained approximation.

Joins are resolved before fitting. A miter is never used as a curved span's
endpoint: inner joins trim the offset, outer joins extend its tangent as a line.
"""
import numpy as np
from . import draft as D, iline as IL
from ._i18n import rpt

FIT_TOL = .01                 # mm, below iline.TOL including stored chords
STORE_TOL = .045              # mm, leaves room for coordinate rounding


def cross(a,b):return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def unit(v):
    norm=np.linalg.norm(v,axis=-1,keepdims=True)
    if np.any(norm<1e-12):raise ValueError(rpt('the edge is too short'))
    return v/norm


class Span:
    def __init__(self,P,d=0.):
        self.P=np.asarray(P,float);self.d=float(d);self.a=0.;self.b=1.;self.vertex_end=self.P[-1].copy()
    @property
    def curved(self):return len(self.P)==4
    def base(self,t):
        t=np.atleast_1d(t).astype(float)[:,None];P=self.P
        if not self.curved:
            B=P[0]+t*(P[-1]-P[0]);V=np.broadcast_to(P[-1]-P[0],B.shape).copy();A=np.zeros_like(V)
        else:
            B=(1-t)**3*P[0]+3*(1-t)**2*t*P[1]+3*(1-t)*t*t*P[2]+t**3*P[3]
            V=3*((1-t)**2*(P[1]-P[0])+2*(1-t)*t*(P[2]-P[1])+t*t*(P[3]-P[2]))
            A=6*((1-t)*(P[2]-2*P[1]+P[0])+t*(P[3]-2*P[2]+P[1]))
        return B,V,A
    def tangent(self,t):
        ts=np.atleast_1d(t);_,V,_=self.base(ts)
        for k in np.flatnonzero(np.linalg.norm(V,axis=1)<1e-12):
            seq=(self.P[1:]-self.P[0]) if ts[k]<.5 else (self.P[-1]-self.P[-2::-1])
            V[k]=next((v for v in seq if np.linalg.norm(v)>1e-12),np.zeros(2))
        return unit(V)
    def at(self,t):
        B,_,_=self.base(t);T=self.tangent(t)
        return B+self.d*np.column_stack([-T[:,1],T[:,0]])
    def derivative(self,t):
        _,V,A=self.base(t);speed=np.linalg.norm(V,axis=1)
        factor=1-self.d*cross(V,A)/np.maximum(speed,1e-12)**3
        return V*factor[:,None]
    def check(self):
        if not self.curved:return
        from numpy.polynomial import Polynomial as Poly
        P=self.P
        c1=3*(P[1]-P[0]);c2=3*(P[2]-2*P[1]+P[0]);c3=P[3]-3*P[2]+3*P[1]-P[0]
        vx,vy=(Poly([c1[k],2*c2[k],3*c3[k]]) for k in range(2))
        ax,ay=vx.deriv(),vy.deriv();jx,jy=ax.deriv(),ay.deriv()
        speed2=vx*vx+vy*vy;dot=vx*ax+vy*ay;cr=vx*ay-vy*ax
        critical=(vx*jy-vy*jx)*speed2-3*cr*dot
        ts=[0.,1.,1e-8,1-1e-8]
        for poly in (dot,critical):
            ts += [float(z.real) for z in poly.roots() if abs(z.imag)<1e-7 and 0<z.real<1]
        ts=np.unique(np.r_[ts,np.linspace(0,1,65)])
        _,V,A=self.base(ts)
        speed=np.linalg.norm(V,axis=1)
        factor=1-self.d*cross(V,A)/np.maximum(speed,1e-12)**3
        interior=(ts>1e-10)&(ts<1-1e-10)
        if np.any(speed[interior]<1e-10) or np.any(factor<=1e-6):
            raise ValueError(rpt('that line bends too tightly for a parallel curve'))
    def samples(self,n=257):
        t=np.linspace(self.a,self.b,n if self.curved else 2)
        return t,self.at(t)


def line(a,b):return Span([a,b])


def _parameters(P,Q,u,steps=4):
    """Local Newton projection in disjoint ordered parameter cells."""
    h=Span(P);u=u.copy()
    for _ in range(steps):
        C,V,A=h.base(u);delta=C-Q
        den=(V*V).sum(1)+(delta*A).sum(1)
        step=(delta*V).sum(1)/np.maximum(den,1e-12)
        low=np.r_[0.,(u[:-1]+u[1:])/2];high=np.r_[(u[:-1]+u[1:])/2,1.]
        u=np.clip(u-step,low+1e-12,high-1e-12);u[0]=0.;u[-1]=1.
    return u


def _fit_target(fn,tangent,a,b,depth=0):
    ts=np.linspace(a,b,65);Q=fn(ts);A,B=Q[0],Q[-1]
    U,V=tangent([a,b]);u=np.linspace(0,1,len(ts))
    for _ in range(12):
        b1=3*(1-u)**2*u;b2=3*(1-u)*u*u
        fixed=((1-u)**3+b1)[:,None]*A+(u**3+b2)[:,None]*B
        M=np.stack([b1[:,None]*U,-b2[:,None]*V],axis=-1).reshape(-1,2)
        alpha=np.linalg.lstsq(M,(Q-fixed).reshape(-1),rcond=None)[0]
        u=_parameters([A,A+max(0.,alpha[0])*U,B-max(0.,alpha[1])*V,B],Q,u)
    ctrl=np.asarray(D._r([A+max(0.,alpha[0])*U,B-max(0.,alpha[1])*V]))
    ends=np.asarray(D._r([A,B]));A,B=ends
    check=np.linspace(0,1,257);target=fn(a+(b-a)*check)
    mapped=_parameters([A,*ctrl,B],target,np.interp(check,np.linspace(0,1,len(u)),u))
    H=Span([A,*ctrl,B]);cubic=H.base(mapped)[0]
    saved=D.bezier_pts(A,*ctrl,B)
    Vfit=H.derivative(mapped)
    direction=tangent(a+(b-a)*check)
    ok=(np.all(alpha>=-1e-9) and np.all(np.diff(mapped)>0) and np.linalg.norm(cubic-target,axis=1).max()<=FIT_TOL
        and np.all(np.einsum('ij,ij->i',Vfit,direction)>-1e-10)
        and D._dist_to_polyline(target,saved).max()<=STORE_TOL
        and D._dist_to_polyline(saved,target).max()<=STORE_TOL)
    if ok:return [(np.array([A,B]),ctrl)]
    if depth>=14 or np.linalg.norm(np.diff(Q,axis=0),axis=1).sum()<.001:
        raise ValueError(rpt('The curve cannot be checked at the saved precision'))
    mid=(a+b)/2
    return _fit_target(fn,tangent,a,mid,depth+1)+_fit_target(fn,tangent,mid,b,depth+1)


def _source(raw,ctrl):
    raw=np.asarray(raw,float)
    if ctrl is not None:return [Span([raw[0],*ctrl,raw[-1]])]
    if len(raw)==2:return [Span(raw)] if np.linalg.norm(raw[-1]-raw[0])>1e-8 else []
    # Preserve imported sampled spans, fitting them in traversal order first.
    lengths=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(raw,axis=0),axis=1))]
    keep=np.r_[True,np.diff(lengths)>1e-10];raw=raw[keep];lengths=lengths[keep]
    if len(raw)<2:raise ValueError(rpt('the edge is too short'))
    if D._dist_to_polyline(raw,raw[[0,-1]]).max()<1e-5:
        direction=raw[-1]-raw[0]
        if np.any(np.diff(raw,axis=0)@direction<-1e-9):
            raise ValueError(rpt('that line bends too tightly for a parallel curve'))
        return [Span(raw[[0,-1]])]
    lengths/=lengths[-1]
    def at(t):return np.column_stack([np.interp(t,lengths,raw[:,k]) for k in range(2)])
    def tangent(t):
        j=np.clip(np.searchsorted(lengths,t,side='right')-1,0,len(raw)-2)
        return unit(raw[j+1]-raw[j])
    return [Span([p[0],*c,p[-1]]) for p,c in _fit_target(at,tangent,0,1)]


def _intersections(a,b):
    ta,A=a.samples();tb,B=b.samples()
    U=np.diff(A,axis=0);V=np.diff(B,axis=0);W=B[:-1][None]-A[:-1,None]
    den=cross(U[:,None],V[None]);good=np.abs(den)>1e-12
    s=cross(W,V[None])/np.where(good,den,1);t=cross(W,U[:,None])/np.where(good,den,1)
    out=[]
    for i,j in np.argwhere(good&(s>=-1e-9)&(s<=1+1e-9)&(t>=-1e-9)&(t<=1+1e-9)):
        x=ta[i]+s[i,j]*(ta[i+1]-ta[i]);y=tb[j]+t[i,j]*(tb[j+1]-tb[j])
        for _ in range(12):
            error=a.at([x])[0]-b.at([y])[0]
            if np.linalg.norm(error)<1e-9:break
            M=np.column_stack([a.derivative([x])[0],-b.derivative([y])[0]])
            if abs(np.linalg.det(M))<1e-12:break
            step=np.linalg.solve(M,error)
            x=np.clip(x-step[0],ta[max(i-1,0)],ta[min(i+2,len(ta)-1)])
            y=np.clip(y-step[1],tb[max(j-1,0)],tb[min(j+2,len(tb)-1)])
        if (a.a-1e-7<=x<=a.b+1e-7 and b.a-1e-7<=y<=b.b+1e-7
                and np.linalg.norm(a.at([x])-b.at([y]))<1e-6):out.append((float(x),float(y)))
    return out


def _join(spans,d):
    bridges=[[] for _ in range(len(spans)-1)]
    for k,(a,b) in enumerate(zip(spans,spans[1:])):
        A=a.at([a.b])[0];B=b.at([b.a])[0]
        U=a.tangent([a.b])[0];V=b.tangent([b.a])[0]
        if (np.linalg.norm(A-B)<1e-6 or
                (float(U@V)>1-1e-8 and np.linalg.norm(A-B)<.001)):continue
        turn=float(cross(U,V));radius=2*abs(d)+.002
        if turn*d>0:
            hits=[(x,y) for x,y in _intersections(a,b) if np.linalg.norm(a.at([x])[0]-a.vertex_end)<=radius]
            if not hits:raise ValueError(rpt('that line bends too tightly for a parallel curve'))
            a.b,b.a=min(hits,key=lambda h:(a.b-h[0])+(h[1]-b.a))
        else:
            den=float(cross(U,V))
            if abs(den)<1e-10:raise ValueError(rpt('that line bends too tightly for a parallel curve'))
            x=float(cross(B-A,V)/den);y=float(cross(B-A,U)/den);J=A+x*U
            if x<-.001 or y>.001 or np.linalg.norm(J-a.vertex_end)>radius:
                raise ValueError(rpt('that line bends too tightly for a parallel curve'))
            # Extending an actual straight span does not introduce an extra vertex.
            if not a.curved:
                a.P=np.array([a.at([a.a])[0],J]);a.d=0.;a.a=0.;a.b=1.
                A=J
            elif np.linalg.norm(J-A)>.0001:bridges[k].append(line(A,J))
            if not b.curved:
                b.P=np.array([J,b.at([b.b])[0]]);b.d=0.;b.a=0.;b.b=1.
            elif np.linalg.norm(J-B)>.0001:bridges[k].append(line(J,B))
        if a.b-a.a<1e-9 or b.b-b.a<1e-9:raise ValueError(rpt('the edge is too short'))
    return [part for k,span in enumerate(spans) for part in [span]+(bridges[k] if k<len(bridges) else [])]


def _clip(pc,spans,d,axis=None):
    from .extend import _ring
    ring=_ring(pc);big=float(np.ptp(ring,axis=0).max())+10*abs(d)
    A=spans[0].at([spans[0].a])[0];B=spans[-1].at([spans[-1].b])[0]
    U=spans[0].tangent([spans[0].a])[0];V=spans[-1].tangent([spans[-1].b])[0]
    extended=[line(A-big*U,A)]+spans+[line(B,B+big*V)]
    starts=ring;vectors=np.roll(ring,-1,axis=0)-ring
    if axis is not None:
        center,direction,_,_,_=axis
        starts=np.vstack([starts,center-2*big*direction])
        vectors=np.vstack([vectors,4*big*direction])
    lengths=[float(np.linalg.norm(np.diff(s.samples()[1],axis=0),axis=1).sum()) for s in extended]
    cum=np.r_[0.,np.cumsum(lengths)];hits=[]
    for k,s in enumerate(extended):
        ts,P=s.samples();local=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1))]
        U=np.diff(P,axis=0);V=vectors;W=starts[None]-P[:-1,None]
        den=cross(U[:,None],V[None]);good=np.abs(den)>1e-12
        x=cross(W,V[None])/np.where(good,den,1);y=cross(W,U[:,None])/np.where(good,den,1)
        for i,j in np.argwhere(good&(x>=-1e-9)&(x<=1+1e-9)&(y>=-1e-9)&(y<=1+1e-9)):
            t=ts[i]+x[i,j]*(ts[i+1]-ts[i])
            low,high=ts[i],ts[i+1]
            fl=float(cross(s.at([low])[0]-starts[j],V[j]))
            for _ in range(40):
                q=s.at([t])[0];f=float(cross(q-starts[j],V[j]));df=float(cross(s.derivative([t])[0],V[j]))
                if abs(f)/max(np.linalg.norm(V[j]),1e-12)<1e-8:break
                if fl*f<=0:high=t
                else:low=t;fl=f
                candidate=t-f/df if abs(df)>1e-12 else np.nan
                t=candidate if low<candidate<high else (low+high)/2
            q=s.at([t])[0];v=float((q-starts[j])@V[j])/max(float(V[j]@V[j]),1e-12)
            residual=abs(float(cross(q-starts[j],V[j])))/max(np.linalg.norm(V[j]),1e-12)
            if s.a-1e-8<=t<=s.b+1e-8 and -1e-7<=v<=1+1e-7 and residual<1e-6:
                station=cum[k]+float(np.interp(t,ts,local));hits.append((station,k,t,axis is not None and j==len(ring)))
    mid=(cum[1]+cum[-2])/2
    left=[h for h in hits if h[0]<mid-1e-8];right=[h for h in hits if h[0]>mid+1e-8]
    if not left or not right:raise ValueError(rpt('no parallel line fits inside the outline'))
    lo=max(left);hi=min(right)
    if axis is not None:
        center,direction,side,start_on,end_on=axis
        if (start_on and not lo[3]) or (end_on and not hi[3]):
            raise ValueError(rpt('no parallel line fits inside the outline'))
    if hi[0]-lo[0]<2*D.MIN_EDGE:raise ValueError(rpt('the edge is too short'))
    kept=extended[lo[1]:hi[1]+1];kept[0].a=lo[2];kept[-1].b=hi[2]
    kept=[s for s in kept if s.b-s.a>1e-9]
    if axis is not None:
        samples=np.vstack([s.samples()[1] for s in kept])
        if (side*cross(direction,samples-center)).min()<-.0001:
            raise ValueError(rpt('no parallel line fits inside the outline'))
    return kept


def build(pc,source,d,extend):
    spans=[];references={}
    for group_id,(raw,ctrl) in enumerate(source):
        group=_source(raw,ctrl)
        for s in group:s.d=d;s.check()
        if ctrl is None and len(raw)>2 and group:
            reference=D._offset(pc,np.asarray(raw,float),abs(d),np.sign(d),False)
            references[group_id]=reference
            for s in group:s.raw_group=group_id
        spans.extend(group)
    if not spans:raise ValueError(rpt('the edge is too short'))
    spans=_join(spans,d)
    if extend:
        axis=None
        if D.symmetric_edit(pc) is not None:
            center,direction=D.self_axis(pc)
            raw=np.vstack([np.asarray(points,float) for points,_ in source])
            signed=cross(direction,raw-center)
            # A half-line ending on the symmetry axis must meet its reflected
            # counterpart there, rather than extend through the other half.
            if min(abs(signed[0]),abs(signed[-1]))<.001 and np.max(np.abs(signed))>.001 and (signed.min()>=-.001 or signed.max()<=.001):
                axis=(center,direction,1 if signed.max()>.001 else -1,abs(signed[0])<.001,abs(signed[-1])<.001)
        spans=_clip(pc,spans,d,axis)
    parts=[];controls=[];groups=[]
    for span in spans:
        fitted=(_fit_target(span.at,span.tangent,span.a,span.b) if span.curved
                else [(span.at([span.a,span.b]),None)])
        for P,C in fitted:
            if parts:
                if np.linalg.norm(P[0]-parts[-1][-1])>.001:raise ValueError(rpt('The curve cannot be checked at the saved precision'))
                P[0]=parts[-1][-1]
            parts.append(P);controls.append(C)
            groups.append(getattr(span,'raw_group',None))
    it={};IL.set_spans(it,parts,controls)
    N,C,_,own=IL.shape(it)
    if not own:raise ValueError(rpt('The curve cannot be checked at the saved precision'))
    # Measure the final stored geometry against the original raw offset, after
    # joins, trimming, fitting, and coordinate rounding; do not add two budgets.
    saved=IL.span_points(it)
    for ident,reference in references.items():
        relevant=[p for p,g in zip(saved,groups) if g==ident]
        if not relevant:continue
        Q=np.vstack(relevant)
        axis=reference[-1]-reference[0]
        if np.linalg.norm(axis)>1e-10 and D._dist_to_polyline(reference,reference[[0,-1]]).max()<1e-5:
            axis=unit(axis);length=float((reference[-1]-reference[0])@axis)
            positions=(Q-reference[0])@axis
            if np.any(np.diff(positions)<-1e-8):raise ValueError(rpt('The curve cannot be checked at the saved precision'))
            lo=max(float(positions[0]),0.);hi=min(float(positions[-1]),length)
            if hi<=lo:continue  # only the separately checked straight extension survived
            stations=np.r_[lo,positions[(positions>lo)&(positions<hi)],hi]
            Q=np.column_stack([np.interp(stations,positions,Q[:,k]) for k in range(2)])
        positions=[]
        for q in Q:
            segment=np.diff(reference,axis=0);length=np.linalg.norm(segment,axis=1)
            frac=np.clip(((q-reference[:-1])*segment).sum(1)/np.maximum(length**2,1e-20),0,1)
            dist=np.linalg.norm(reference[:-1]+segment*frac[:,None]-q,axis=1)
            stations=np.r_[0.,np.cumsum(length)][:-1]+frac*length
            matches=stations[dist<dist.min()+.0001]
            if np.ptp(matches)>.001:
                raise ValueError(rpt('The curve cannot be checked at the saved precision'))
            positions.append(float(stations[dist.argmin()]))
        if np.any(np.diff(positions)<-.001) or positions[-1]<=positions[0]:
            raise ValueError(rpt('The curve cannot be checked at the saved precision'))
        R=IL._section(reference,positions[0],positions[-1])
        if max(D._dist_to_polyline(Q,R).max(),D._dist_to_polyline(R,Q).max())>STORE_TOL:
            raise ValueError(rpt('The curve cannot be checked at the saved precision'))
    # Handles at newly fitted subdivision points remain tangent-continuous.
    smooth=[]
    for k in range(1,len(N)-1):
        if C[k-1] is None or C[k] is None:continue
        U=N[k]-C[k-1][1];V=C[k][0]-N[k]
        if min(np.linalg.norm(U),np.linalg.norm(V))<1e-10:continue
        if abs(float(cross(unit(U),unit(V))))<.001 and float(U@V)>0:smooth.append(k)
    if smooth:it['smooth_nodes']=smooth
    return it

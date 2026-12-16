// The distribution table of the distribution explorer (and the widgets that reuse it).
// Ported from the statistics prototype: each family lists its parameters
// (label, key, min, max, step, initial), support or domain, pmf or density, CDF,
// mean, variance and its formula in TeX.
import { R, range, lg, lC, Phi, gammp, ibeta } from './_lib.js';

// P: [label, key, min, max, step, init]
const DIST={
bern:{n:'Bernoulli(p)',d:1,P:[['p','p',.05,.95,.01,.3]],sup:q=>[0,1],f:(x,q)=>x===1?q.p:1-q.p,m:q=>q.p,v:q=>q.p*(1-q.p),
 tx:R`p(1)=p,\ p(0)=1-p.\ \ E[X]=p,\ \mathrm{Var}(X)=p(1-p).\ \text{Not on the sheet.}`},
bin:{n:'Binomial(n, p)',d:1,P:[['n','n',1,60,1,12],['p','p',.02,.98,.01,.35]],sup:q=>range(0,q.n),f:(x,q)=>Math.exp(lC(q.n,x)+x*Math.log(q.p)+(q.n-x)*Math.log(1-q.p)),m:q=>q.n*q.p,v:q=>q.n*q.p*(1-q.p),
 tx:R`p(i)=\binom{n}{i}p^i(1-p)^{n-i},\ i=0,\dots,n.\ \ E[X]=np,\ \mathrm{Var}(X)=np(1-p).\ \text{Sheet T7.1.}`},
pois:{n:'Poisson(λ)',d:1,P:[['λ','l',.2,20,.1,3]],sup:q=>range(0,Math.ceil(q.l+6*Math.sqrt(q.l)+4)),f:(x,q)=>Math.exp(-q.l+x*Math.log(q.l)-lg(x+1)),m:q=>q.l,v:q=>q.l,
 tx:R`p(i)=e^{-\lambda}\frac{\lambda^i}{i!},\ i=0,1,\dots\ \ E[X]=\mathrm{Var}(X)=\lambda.\ \text{Sheet T7.1.}`},
geom:{n:'Geometric(p)',d:1,P:[['p','p',.05,.95,.01,.3]],sup:q=>range(1,Math.min(200,Math.ceil(Math.log(1e-7)/Math.log(1-q.p))+1)),f:(x,q)=>Math.pow(1-q.p,x-1)*q.p,m:q=>1/q.p,v:q=>(1-q.p)/q.p**2,
 tx:R`P(X=n)=(1-p)^{n-1}p,\ n=1,2,\dots\ \text{(trials until first success)}.\ \ E[X]=\tfrac1p,\ \mathrm{Var}(X)=\tfrac{1-p}{p^2}.`},
nbin:{n:'Negative binomial(r, p)',d:1,P:[['r','r',1,10,1,3],['p','p',.1,.95,.01,.4]],sup:q=>range(q.r,Math.ceil(q.r/q.p+11*Math.sqrt(q.r*(1-q.p))/q.p+12)),f:(x,q)=>Math.exp(lC(x-1,q.r-1)+q.r*Math.log(q.p)+(x-q.r)*Math.log(1-q.p)),m:q=>q.r/q.p,v:q=>q.r*(1-q.p)/q.p**2,
 tx:R`P(X=n)=\binom{n-1}{r-1}p^r(1-p)^{n-r},\ n\ge r\ \text{(trials until the }r\text{th success)}.\ \ E[X]=\tfrac rp,\ \mathrm{Var}(X)=\tfrac{r(1-p)}{p^2}.`},
hyp:{n:'Hypergeometric(n, N, m)',d:1,P:[['N (balls)','N',4,60,1,20],['m (white)','m',1,60,1,8],['n (drawn)','n',1,60,1,6]],
 fix:q=>{q.m=Math.min(q.m,q.N);q.n=Math.min(q.n,q.N)},
 sup:q=>range(Math.max(0,q.n-(q.N-q.m)),Math.min(q.n,q.m)),f:(i,q)=>Math.exp(lC(q.m,i)+lC(q.N-q.m,q.n-i)-lC(q.N,q.n)),m:q=>q.n*q.m/q.N,v:q=>q.N>1?q.n*(q.m/q.N)*(1-q.m/q.N)*(q.N-q.n)/(q.N-1):0,
 tx:R`P(X=i)=\frac{\binom{m}{i}\binom{N-m}{n-i}}{\binom{N}{n}}.\ \ E[X]=\tfrac{nm}{N},\ \mathrm{Var}(X)=n\tfrac mN\big(1-\tfrac mN\big)\tfrac{N-n}{N-1}.\ \text{Not on the sheet.}`},
unif:{n:'Uniform(α, β)',d:0,P:[['α','a',-5,4,.1,0],['β','b',-4,6,.1,2]],fix:q=>{if(q.b<q.a+.2)q.b=+(q.a+.2).toFixed(1)},
 dom:q=>{const w=q.b-q.a;return[q.a-.3*w,q.b+.3*w]},f:(x,q)=>x>=q.a&&x<=q.b?1/(q.b-q.a):0,F:(x,q)=>Math.min(1,Math.max(0,(x-q.a)/(q.b-q.a))),m:q=>(q.a+q.b)/2,v:q=>(q.b-q.a)**2/12,
 tx:R`f(x)=\frac{1}{\beta-\alpha},\ \alpha\lt x\lt\beta.\ \ E[X]=\tfrac{\alpha+\beta}2,\ \mathrm{Var}(X)=\tfrac{(\beta-\alpha)^2}{12}.\ \text{Sheet T7.2.}`},
norm:{n:'Normal(μ, σ²)',d:0,P:[['μ','mu',-5,5,.1,0],['σ','s',.2,4,.05,1]],dom:q=>[q.mu-4*q.s,q.mu+4*q.s],f:(x,q)=>Math.exp(-((x-q.mu)**2)/(2*q.s*q.s))/(q.s*Math.sqrt(2*Math.PI)),F:(x,q)=>Phi((x-q.mu)/q.s),m:q=>q.mu,v:q=>q.s*q.s,
 tx:R`f(x)=\frac{1}{\sqrt{2\pi}\sigma}e^{-(x-\mu)^2/2\sigma^2}.\ \ F(x)=\Phi\!\big(\tfrac{x-\mu}{\sigma}\big),\ \Phi(-x)=1-\Phi(x).`},
expo:{n:'Exponential(λ)',d:0,P:[['λ','l',.1,5,.05,1.5]],dom:q=>{const r=6.9/q.l;return[-.06*r,r]},f:(x,q)=>x<0?0:q.l*Math.exp(-q.l*x),F:(x,q)=>x<0?0:1-Math.exp(-q.l*x),m:q=>1/q.l,v:q=>1/q.l**2,
 tx:R`f(x)=\lambda e^{-\lambda x},\ x\ge0;\ \ F(x)=1-e^{-\lambda x}.\ \ E[X]=\tfrac1\lambda,\ \mathrm{Var}(X)=\tfrac1{\lambda^2}.\ \text{Memoryless.}`},
gam:{n:'Gamma(α, λ)',d:0,P:[['α','a',.5,12,.1,2.5],['λ','l',.2,5,.05,1]],dom:q=>[0,(q.a+6*Math.sqrt(q.a)+2)/q.l],f:(x,q)=>x<=0?0:Math.exp(Math.log(q.l)-q.l*x+(q.a-1)*Math.log(q.l*x)-lg(q.a)),F:(x,q)=>gammp(q.a,q.l*Math.max(0,x)),m:q=>q.a/q.l,v:q=>q.a/q.l**2,
 tx:R`f(x)=\frac{\lambda e^{-\lambda x}(\lambda x)^{\alpha-1}}{\Gamma(\alpha)},\ x\ge0.\ \ E[X]=\tfrac\alpha\lambda,\ \mathrm{Var}(X)=\tfrac{\alpha}{\lambda^2}.\ \text{Sheet T7.2 (as } (s,\lambda)).`},
beta:{n:'Beta(a, b)',d:0,P:[['a','a',.5,8,.1,2],['b','b',.5,8,.1,5]],dom:q=>[-.05,1.05],f:(x,q)=>x<=0||x>=1?0:Math.exp((q.a-1)*Math.log(x)+(q.b-1)*Math.log(1-x)+lg(q.a+q.b)-lg(q.a)-lg(q.b)),F:(x,q)=>ibeta(q.a,q.b,x),m:q=>q.a/(q.a+q.b),v:q=>q.a*q.b/((q.a+q.b)**2*(q.a+q.b+1)),
 tx:R`f(x)=\frac{x^{a-1}(1-x)^{b-1}}{B(a,b)},\ 0\lt x<1,\ B(a,b)=\tfrac{\Gamma(a)\Gamma(b)}{\Gamma(a+b)}.\ \ E[X]=\tfrac{a}{a+b}.\ \text{Not on the sheet.}`}
};

const discF=(x,q,D)=>{let s=0;for(const k of D.sup(q)){if(k<=x+1e-9)s+=D.f(k,q);else break}return Math.min(1,s)};
const Fv=(D,q,x)=>D.d?discF(x,q,D):D.F(x,q);

export { DIST, discF, Fv };

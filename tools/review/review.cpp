// Lida / Studio mesh review. World axes: X right, Y up, Z towards camera, mm.
// Freestanding wasm32. Host reserves linear memory after __heap_base.
using U = unsigned;
struct Vec {
    float x,y,z;
    Vec operator+(Vec b)const{return {x+b.x,y+b.y,z+b.z};}
    Vec operator-(Vec b)const{return {x-b.x,y-b.y,z-b.z};}
    Vec operator*(float k)const{return {x*k,y*k,z*k};}
    float dot(Vec b)const{return x*b.x+y*b.y+z*b.z;}
    Vec cross(Vec b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    float len()const{return __builtin_sqrtf(dot(*this));}
};
struct Tri { U a,b,c; };
struct Vertex { Vec pos,normal; float displacement; };
extern "C" unsigned char __heap_base;
extern "C" U start(){return (U)&__heap_base;}
// Polyline length, half-length difference, cosine and index of sharpest bend.
extern "C" int pathMetrics(U n,const Vertex* v,U size,const U* ids,float* res){
    if(size<3||ids[0]>=n)return -1;
    Vec prev{};
    double sum=0,diff=0;
    float dot=1;
    U at=1;
    for(U i=1;i<size;i++){
        if(ids[i]>=n)return -1;
        Vec edge=v[ids[i]].pos-v[ids[i-1]].pos;
        float length=edge.len();
        if(!(length>1e-7f))return -1;
        sum+=length;
        diff+=i*2<size?length:(i*2>size?-length:0);
        Vec dir=edge*(1.f/length);
        if(i>1&&dir.dot(prev)<dot){dot=dir.dot(prev);at=i-1;}
        prev=dir;
    }
    res[0]=sum;res[1]=__builtin_fabs(diff);res[2]=dot;res[3]=float(at);
    return 0;
}
extern "C" int pose(U n,U nt,const Vec* rest,const Vec* delta,const float* weights,
                      const Tri* tris,Vertex* out,float sy,float sz,float ca,float sa,
                      float correction,float* result){
    Vec hinge{0,sy,sz};
    float largest=0;
    for(U i=0;i<n;i++){
        Vec a=rest[i]+delta[i]*correction;
        Vec p=a-hinge;
        Vec turn={p.x,ca*p.y-sa*p.z,sa*p.y+ca*p.z};
        Vec final=a+(turn-p)*weights[i];
        float d=(final-rest[i]).len();
        if(d>largest)largest=d;
        out[i]={final,{0,0,0},d};
    }
    U flat=0;
    for(U j=0;j<nt;j++){
        auto t=tris[j];
        if(t.a>=n||t.b>=n||t.c>=n)return -1;
        auto& a=out[t.a]; auto& b=out[t.b]; auto& c=out[t.c];
        Vec normal=(b.pos-a.pos).cross(c.pos-a.pos);
        if(normal.dot(normal)<1e-16f)flat++;
        a.normal=a.normal+normal;
        b.normal=b.normal+normal;
        c.normal=c.normal+normal;
    }
    for(U j=0;j<n;j++){
        auto& norm=out[j].normal;
        float d=norm.len();
        if(d>1e-12f)norm=norm*(1.f/d);
    }
    result[0]=largest;
    return (int)flat;
}
extern "C" int measure(U n,const Vec* rest,const Vertex* out,const U* ids,float* result,float py,float pz,float ca,float sa){
    for(U i=0;i<9;i++)if(ids[i]>=n)return -1;
    if(ids[5]>ids[6]||ids[7]>ids[8])return -1;
    auto&a=out[ids[0]].pos;auto&b=out[ids[1]].pos;
    result[1]=a.y-b.y;
    result[2]=result[1]-(rest[ids[0]].y-rest[ids[1]].y);
    result[3]=(out[ids[2]].pos-out[ids[3]].pos).len();
    result[4]=out[ids[4]].displacement;
    result[5]=result[6]=result[7]=0;
    for(U i=ids[5];i<=ids[6];i++)if(out[i].displacement>result[5])result[5]=out[i].displacement;
    for(U i=ids[7];i<=ids[8];i++){
        if(out[i].displacement>result[6])result[6]=out[i].displacement;
        Vec p=rest[i];
        Vec target={p.x,py+ca*(p.y-py)-sa*(p.z-pz),pz+sa*(p.y-py)+ca*(p.z-pz)};
        float err=(out[i].pos-target).len();
        if(err>result[7])result[7]=err;
    }
    return 0;
}
// Orthographic projection with a fixed target, same pose across all synchronized views.
extern "C" void camera(float* m,float a,float b,float c,float d,float x,float y,float z,float sx,float sy,float depth){
    Vec right{a,0,-b}, up{-b*d,c,-a*d}, forward{b*c,d,a*c};
    Vec center{x,y,z};
    Vec axes[3]={right*sx,up*sy,forward*(-depth)};
    for(U i=0;i<3;i++){
        m[i]=axes[i].x;m[i+4]=axes[i].y;m[i+8]=axes[i].z;m[i+12]=-axes[i].dot(center);
    }
    m[3]=m[7]=m[11]=0;m[15]=1;
}

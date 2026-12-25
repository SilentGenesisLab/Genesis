// One CUDA thread per line of sight. Never truncate a dense grid tile.
extern "C" __global__ void raycast(int count, int cols, const int *head,
    const int *next, const float *eye, float *act) {
    const int q=blockIdx.x*blockDim.x + threadIdx.x;
    const int i=q/RAYS, ray=q%RAYS;
    if(i>=count) return;
    const float *me=eye+7*i;
    float x=me[0], y=me[1], dx,dy;
    sincosf(me[3]+ray*me[4],&dy,&dx);
    int cx=int(x/CELL), cy=int(y/CELL);
    int sx=dx>0?1:-1, sy=dy>0?1:-1;
    float ix=1.f/fmaxf(fabsf(dx),1.e-12f);
    float iy=1.f/fmaxf(fabsf(dy),1.e-12f);
    float tx=(CELL*(cx+(sx>0))-x)*sx*ix;
    float ty=(CELL*(cy+(sy>0))-y)*sy*iy;
    float best=me[5], sign=0;
    while(cx>=0 && cx<cols && cy>=0 && cy<cols){
        for(int u=head[cy*cols+cx];u>=0;u=next[u]){
            int j=u/4;
            if(i==j) continue;
            const float *other=eye+7*j;
            float xx=other[0]-x, yy=other[1]-y;
            float front=xx*dx+yy*dy;
            if(front<=0) continue;
            float offset=xx*dy-yy*dx;
            float disc=other[2]*other[2]-offset*offset;
            if(disc<0) continue;
            float d=fmaxf(0,front-sqrtf(disc));
            if(d<best){
                best=d;
                sign=me[6]==other[6] ? -1 : 1;
            }
        }
        if(fminf(tx,ty)>=best) break;
        if(tx<ty){cx+=sx;tx+=CELL*ix;}
        else {cy+=sy;ty+=CELL*iy;}
    }
    act[i*NODES+ray]=sign*(1.f-best/me[5]);
}

extern "C" __global__ void network(int count,const float *dna,float *act,int eco) {
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=count) return;
    const float *g=dna+i*NG;
    float *a=act+i*NODES;
    if(!eco){
        a[RAYS]=1;
        for(int j=RAYS+1;j<INPUTS;++j)a[j]=0;
    }
    for(int j=INPUTS;j<NODES;++j) a[j]=0;
    int prev=0;
    for(int k=BASE;k<BASE+3*int(g[NE]);k+=3){
        int src=int(g[k]), dst=int(g[k+1]);
        if(prev && dst!=prev) a[prev]=tanhf(a[prev]);
        a[dst]+=a[src]*g[k+2];
        prev=dst;
    }
    if(prev) a[prev]=tanhf(a[prev]);
}


// One agent per lane. Pack at most eight indices, but always return the
// complete count. The CPU repeats the exact scan for any overflowing list.
extern "C" __global__ void broad(int n,int cols,const int* head,const int* next,
                                 const float *xy,int *packed,int *counts) {
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=n) return;
    float x=xy[3*i], y=xy[3*i+1], r=xy[3*i+2];
    int cx=int(x/CELL),cy=int(y/CELL),crowd=0,total=0;
    for(int v=max(0,cy-1); v<min(cols,cy+2); ++v){
        for(int u=max(0,cx-1); u<min(cols,cx+2); ++u){
            for(int j=head[v*cols+u];j>=0;j=next[j]){
                float dx=x-xy[3*j],dy=y-xy[3*j+1];
                float d=dx*dx+dy*dy;
                if(i==j||d>CELL*CELL)continue;
                ++crowd;
                float dist=r+xy[3*j+2];
                if(j>i&&d<=dist*dist){
                    ++total;
                    if(total<=8)packed[i*9+total]=j;
                }
            }
        }
    }
    packed[i*9]=total;
    counts[i]=crowd;
}

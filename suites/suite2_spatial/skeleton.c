#include <assert.h>
#include <stdio.h>
typedef struct {int u,v,dir;} Road;
/* For a marked intercluster road, any full traversal meets its interior port.
   A marked intracluster road instead disables the entire nonterminal cluster. */
static int reachable(int n,const int *group,const Road *roads,int m,int marked){
    int adj[5]={0},blocked=0,s=group[0],t=group[n-1];
    for(int e=0;e<m;e++){
        int u=group[roads[e].u],v=group[roads[e].v];
        if(marked>>e&1){if(u==v)blocked|=1<<u;continue;}
        if(roads[e].dir&1)adj[u]|=1<<v;
        if(roads[e].dir&2)adj[v]|=1<<u;
    }
    blocked&=~((1<<s)|(1<<t));
    int seen=1<<s;
    for(int i=0;i<n;i++) for(int u=0;u<n;u++)
        if(seen>>u&1)seen|=adj[u]&~blocked;
    return seen>>t&1;
}
int main(void){
    const int id[]={0,1,2,3,4},coarse[]={0,1,1,2};
    Road pairs[6];int np=0;
    for(int u=0;u<4;u++)for(int v=u+1;v<4;v++)pairs[np++]=(Road){u,v,0};
    int configs=0,witness=0;
    for(int subset=1;subset<64;subset++){
        int m=__builtin_popcount((unsigned)subset);
        if(m>3)continue;
        Road r[3];int m3=1,j=0;
        for(int e=0;e<6;e++)if(subset>>e&1){r[j++]=pairs[e];m3*=3;}
        for(int code=0;code<m3;code++){
            int x=code;
            for(int e=0;e<m;e++){r[e].dir=x%3+1;x/=3;}
            int p[8],h[8];
            for(int f=0;f<(1<<m);f++){p[f]=reachable(4,id,r,m,f);h[f]=reachable(4,coarse,r,m,f);}
            for(int a=1;a<(1<<m);a++)for(int b=1;b<(1<<m);b++){
                configs++; witness+=p[0]&&h[0]&&!p[a]&&h[a]&&p[b]&&!h[b];
            }
        }
    }
    assert(configs==27693 && witness==0);
    printf("{\"minimal_skeleton\":{\"configurations\":%d,\"witnesses\":%d},\"radius_reversal\":[",configs,witness);
    Road roads[]={{0,1,1},{0,2,1},{1,4,1},{1,2,1},{2,3,1}};
    int xy[][2]={{0,0},{45,0},{55,0},{55,25},{160,0}},radius[]={0,15,20,30,50};
    for(int k=0;k<5;k++){
        int group[]={0,1,2,3,4},rad=radius[k];
        for(int i=0;i<5;i++)for(int j=0;j<i;j++){
            int dx=xy[i][0]-xy[j][0],dy=xy[i][1]-xy[j][1];
            if(dx*dx+dy*dy<=rad*rad){
                int old=group[i],val=group[j];for(int v=0;v<5;v++)if(group[v]==old)group[v]=val;
            }
        }
        int z=9,best=-1,ties=0,leak=-1;
        for(int plan=0;plan<8;plan++){
            int selected=((plan&1)?1:0)|((plan&2)?16:0)|((plan&4)?4:0);
            int cost=((plan&1)!=0)+((plan&2)!=0)+3*((plan&4)!=0);
            if(!reachable(5,group,roads,5,selected)){
                if(cost<z){z=cost;best=plan;ties=0;leak=reachable(5,id,roads,5,selected);}
                if(cost==z)ties++;
            }
        }
        assert(ties==1 && (best==1 || best==2 || best==4));
        printf("%s{\"R\":%d,\"optimal_cost\":%d,\"plan\":\"%c\",\"physical_leaks\":%d}",k?",":"",rad,z,best==1?'A':best==2?'B':'C',leak);
    }
    printf("]}\n");
}

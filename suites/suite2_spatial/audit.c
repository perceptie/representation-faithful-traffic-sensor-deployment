/* Exhaustive orbit-weighted audit of labelled loopless digraphs (n = 4,5).
   Units are ordered surviving pairs, selections and site-respecting partitions. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef uint64_t Count;
enum { MAXN=5, MAXMASK=32, MAXPART=52, MAXCOLOUR=203 };
typedef struct { int id[MAXN], image[MAXMASK], pairs; } Partition;
typedef struct { int id[MAXN], pairs, keep[MAXMASK], count, worst[MAXN]; } Colour;
static Partition part[MAXPART];
static Colour col[MAXCOLOUR];
static int np,nc,n,all,edge[MAXN][MAXN],moves[120][20],nm;

static int pairmask(const int *id){
    int b=1,result=0;
    for(int i=0;i<n;i++) for(int j=i+1;j<n;j++,b<<=1)
        if(id[i]==id[j]) result|=b;
    return result;
}
static void generate(int *ids,int i,int maxid,int colour){
    if(i<n){
        for(int k=0;k<=maxid+1;k++) {
            ids[i]=k; generate(ids,i+1,k>maxid?k:maxid,colour);
        }
        return;
    }
    if(!colour){
        Partition *p=&part[np++];
        memcpy(p->id,ids,n*sizeof(int)); p->pairs=pairmask(ids);
        for(int mask=0;mask<=all;mask++){
            int img=0;
            for(int u=0;u<n;u++) if(mask>>u&1) img|=1<<ids[u];
            p->image[mask]=img;
        }
    } else {
        Colour *c=&col[nc++];
        memcpy(c->id,ids,n*sizeof(int)); c->pairs=pairmask(ids);
        c->count=1<<maxid;
        for(int s=0;s<c->count;s++){
            c->keep[s]=0;
            for(int u=0;u<n;u++) if(!ids[u] || !(s>>(ids[u]-1)&1)) c->keep[s]|=1<<u;
        }
        for(int u=0;u<n;u++){
            c->worst[u]=0;
            for(int v=0;v<n;v++) if(!ids[v] || ids[v]==ids[u]) c->worst[u]|=1<<v;
        }
    }
}
static void perms(int *p,int i,int used){
    if(i<n){
        for(int v=0;v<n;v++) if(!(used>>v&1)){
            p[i]=v; perms(p,i+1,used|(1<<v));
        }
    } else {
        for(int u=0;u<n;u++) for(int v=0;v<n;v++) if(u!=v)
            moves[nm][edge[u][v]]=1<<edge[p[u]][p[v]];
        nm++;
    }
}
static void close_graph(const int *adj,int keep,int *row){
    for(int u=0;u<n;u++) row[u]=(keep>>u&1)?(adj[u]|(1<<u))&keep:0;
    for(int k=0;k<n;k++) for(int u=0;u<n;u++)
        if(row[u]>>k&1) row[u]|=row[k];
}
static void run(int size){
    clock_t start=clock();
    n=size; all=(1<<n)-1; np=nc=nm=0;
    int bits=0,ids[MAXN]={0};
    for(int u=0;u<n;u++) for(int v=0;v<n;v++) if(u!=v) edge[u][v]=bits++;
    generate(ids,0,-1,0); generate(ids,0,0,1); perms(ids,0,0);
    int count=1<<bits;
    unsigned char *seen=calloc(count,1); assert(seen);
    Count labelled=0,orbits=0,strict=0,strict_exact=0,candidates=0,direct=0,exact=0,mismatch=0,partial=0;
    Count signs_count[4]={0},pair_tests=0,projection_errors=0;
    for(int code=0;code<count;code++){
        if(seen[code]) continue;
        int weight=0;
        for(int k=0;k<nm;k++){
            int img=0;
            for(int x=code;x;x&=x-1) img|=moves[k][__builtin_ctz((unsigned)x)];
            if(!seen[img]){ seen[img]=1;weight++; }
        }
        labelled+=weight; orbits++;
        int adj[MAXN]={0},raw[MAXMASK][MAXN];
        for(int u=0;u<n;u++) for(int v=0;v<n;v++)
            if(u!=v && (code>>edge[u][v]&1)) adj[u]|=1<<v;
        for(int k=0;k<=all;k++) close_graph(adj,k,raw[k]);
        uint32_t bad[MAXPART]={0};
        for(int j=0;j<np;j++){
            const Partition *p=&part[j];
            int qa[MAXN]={0},qr[MAXMASK][MAXN],signs=0;
            for(int u=0;u<n;u++) qa[p->id[u]]|=p->image[adj[u]];
            for(int k=0;k<=all;k++) close_graph(qa,k,qr[k]);
            for(int k=0;k<=all;k++){
                int image=p->image[k], strong=p->image[all]&~p->image[all^k];
                for(int u=0;u<n;u++) if(k>>u&1){
                    if(p->image[raw[k][u]] & ~qr[image][p->id[u]]) projection_errors+=weight;
                    for(int v=0;v<n;v++) if(k>>v&1){
                        int reachable=raw[k][u]>>v&1;
                        int quotient=qr[image][p->id[u]]>>p->id[v]&1;
                        int hit=qr[strong][p->id[u]]>>p->id[v]&1;
                        if(reachable!=quotient) bad[j]|=UINT32_C(1)<<k;
                        signs |= reachable&&!hit ? 1 : !reachable&&hit ? 2 : 0;
                        pair_tests+=weight;
                    }
                }
            }
            signs_count[signs]+=weight;
        }
        for(int cidx=0;cidx<nc;cidx++){
            const Colour *c=&col[cidx];
            int allowed=0,bit=1,groups[MAXN]={0};
            uint32_t masks=0;
            for(int k=0;k<c->count;k++) masks|=UINT32_C(1)<<c->keep[k];
            for(int u=0;u<n;u++) for(int v=u+1;v<n;v++,bit<<=1)
                if(c->id[u]==c->id[v] && (raw[c->worst[u]][u]>>v&1) && (raw[c->worst[u]][v]>>u&1)){
                    allowed|=bit; groups[u]++;groups[v]++;
                }
            for(int u=0;u<n;u++) if(c->id[u] && groups[u]){
                int k=0;for(int v=0;v<n;v++) k+=c->id[u]==c->id[v];
                if(groups[u]+1<k){partial+=weight;break;}
            }
            for(int j=0;j<np;j++){
                int pairs=part[j].pairs;
                if(pairs&~c->pairs) continue;
                int good=!(bad[j]&masks), predicted=!(pairs&~allowed);
                candidates+=weight;direct++;
                if(good) exact+=weight;
                if(good!=predicted) mismatch+=weight;
                if(pairs!=allowed && !(allowed&~pairs)){strict+=weight;if(good)strict_exact+=weight;}
            }
        }
    }
    free(seen);
    assert(labelled==(unsigned)count && !projection_errors && !mismatch && !strict_exact);
    printf("{\"n\":%d,\"labelled_graphs\":%llu,\"orbits\":%llu,\"partitions\":%d,\"colours\":%d,",n,(unsigned long long)labelled,(unsigned long long)orbits,np,nc);
    #define FIELD(k,v) printf("\"%s\":%llu,",k,(unsigned long long)(v))
    FIELD("candidate_partitions_orbit_representatives",direct); FIELD("candidate_partitions_weighted",candidates);
    FIELD("exact_partitions_weighted",exact);FIELD("partial_cases",partial);FIELD("strict_coarsenings_weighted",strict);
    FIELD("refinement_iff_exact_discrepancies",mismatch);FIELD("exact_strict_coarsenings",strict_exact);
    FIELD("surviving_pair_plan_tests",pair_tests);FIELD("survival_projection_violations",projection_errors);
    FIELD("graph_partition_pairs",labelled*np);FIELD("graph_colour_cases",labelled*nc);
    FIELD("block_on_any_deleted_exact",signs_count[0]);FIELD("block_on_any_deleted_optimistic_only",signs_count[1]);
    FIELD("block_on_any_deleted_conservative_only",signs_count[2]);FIELD("block_on_any_deleted_incomparable",signs_count[3]);
    printf("\"cpu_seconds\":%.6f}",(double)(clock()-start)/CLOCKS_PER_SEC);
}
int main(void){printf("[");run(4);printf(",");run(5);printf("]\n");return 0;}

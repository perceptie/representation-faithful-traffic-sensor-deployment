#include <algorithm>
#include <cstdint>
#include <deque>
#include <limits>
#include <set>
#include <vector>

// Enumerate physically replayable affordable disconnections for a single OD.
// The action incidence is disjoint at vertices. One action may label many vertices.
class Enumeration {
    int n, m, s, t;
    const int *off, *adj, *owner, *cost;
    std::vector<unsigned char> selected, banned, packing_block, test_block;
    std::vector<int> dist, pred, visited, q, path_labels, mark, chosen;
    int epoch=0, stamp=0;
    std::set<std::vector<int>> result;
    int (*emit)(const int*,int,void*);
    void* ctx;
public:
    Enumeration(int nv,int na,const int* offsets,const int* arcs,const int* own,const int* prices,
                int source,int target,int (*fn)(const int*,int,void*),void* context)
        :n(nv),m(na),s(source),t(target),off(offsets),adj(arcs),owner(own),cost(prices),
         selected(m),banned(m),packing_block(m),test_block(m),dist(n),pred(n),visited(n),q(n),mark(m),emit(fn),ctx(context){}
    bool open(int a) const {return a<0 || !(selected[a]||packing_block[a]||test_block[a]);}
    bool available(int a,int left) const {return a>=0 && !banned[a] && cost[a]<=left;}
    bool reachable() {
        ++epoch; int head=0,tail=0;q[tail++]=s;visited[s]=epoch;
        while(head<tail){
            int u=q[head++]; if(u==t) return true;
            for(int j=off[u];j<off[u+1];++j){
                int v=adj[j]; if(visited[v]==epoch || !open(owner[v])) continue;
                visited[v]=epoch;q[tail++]=v;
            }
        }
        return false;
    }
    bool path(int left,std::vector<int>& support){
        // Minimize occurrences of still-affordable labels, then collect distinct actions.
        ++epoch;std::deque<int> queue;queue.push_back(s);dist[s]=0;visited[s]=epoch;
        bool found=false;
        while(!queue.empty()){
            int u=queue.front();queue.pop_front();
            if(u==t){found=true;break;}
            for(int j=off[u];j<off[u+1];++j){
                int v=adj[j],a=owner[v];if(!open(a))continue;
                int add=available(a,left),d=dist[u]+add;
                if(visited[v]==epoch && dist[v]<=d)continue;
                dist[v]=d;visited[v]=epoch;pred[v]=u;
                if(add)queue.push_back(v);else queue.push_front(v);
            }
        }
        if(!found)return false;
        ++stamp;
        for(int v=t;v!=s;v=pred[v]){
            int a=owner[v];if(available(a,left)&&mark[a]!=stamp){mark[a]=stamp;support.push_back(a);}
        }
        return true;
    }
    void record(){
        std::vector<int> sol=chosen;std::sort(sol.begin(),sol.end());
        if(result.insert(sol).second && emit(sol.data(),int(sol.size()),ctx))throw 1;
        if(result.size()>250000)throw 1;
    }
    void single(const std::vector<int>& actions,int l,int r,std::vector<int>& hits){
        if(l>=r)return;
        for(int i=l;i<r;++i)test_block[actions[i]]=1;
        bool live=reachable();
        for(int i=l;i<r;++i)test_block[actions[i]]=0;
        if(live)return; // Even deleting the entire group leaves a path.
        if(r-l==1){chosen.push_back(actions[l]);record();chosen.pop_back();hits.push_back(actions[l]);return;}
        int mid=l+(r-l)/2;single(actions,l,mid,hits);single(actions,mid,r,hits);
    }
    void search(int left, int min_cost){
        std::vector<int> branch,blocked;
        int lower=0,packs=0;bool impossible=false;
        while(true){
            std::vector<int> row;
            if(!path(left,row)){
                if(blocked.empty())record();
                break;
            }
            if(row.empty()){impossible=true;break;}
            ++packs;
            if(branch.empty()||row.size()<branch.size())branch=row;
            int k=std::numeric_limits<int>::max();
            for(int a:row){k=std::min(k,cost[a]);packing_block[a]=1;blocked.push_back(a);}
            lower+=k;
            if(lower>left){impossible=true;break;}
        }
        for(int a:blocked)packing_block[a]=0;
        if(impossible||branch.empty())return;
        std::vector<int> singles;
        if(packs==1)single(branch,0,int(branch.size()),singles);
        if(left<2*min_cost)return;
        for(int a:singles)banned[a]=1;
        std::sort(branch.begin(),branch.end(),[this](int a,int b){return cost[a]==cost[b]?a<b:cost[a]<cost[b];});
        for(int a:branch){
            if(banned[a])continue;
            chosen.push_back(a);selected[a]=1;
            search(left-cost[a],min_cost);
            chosen.pop_back();selected[a]=0;banned[a]=1;
        }
        for(int a:branch)banned[a]=0;
    }
};
extern "C" int enumerate_separators(int n,int m,const int* offsets,const int* adj,const int* owner,
                                     const int* cost,int s,int t,int budget,int (*emit)(const int*,int,void*),void* ctx){
    try{
        Enumeration e(n,m,offsets,adj,owner,cost,s,t,emit,ctx);
        e.search(budget,*std::min_element(cost,cost+m));return 0;
    }catch(...){return -1;}
}

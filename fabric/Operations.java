package mcmcp;

import com.google.gson.*;
import java.util.*;
import net.minecraft.class_2338;
import net.minecraft.class_2680;
import static mcmcp.Journal.*;
import static mcmcp.Game.*;

final class Operations {
    final Bridge.Link link;
    String saveKey;
    Entry preview;
    long validUntil;
    Operations(Bridge.Link l) { link=l; }

    JsonObject run(JsonObject request) throws Exception {
        String tool=request.get("tool").getAsString();
        JsonObject a=request.getAsJsonObject("args");
        if(tool.equals("mc_status")) return link.call(g->g.status(link.session));
        check(a.get("session").getAsString().equals(link.session),"Wrong session. Call mc_status first.");
        String key=link.call(g->{
            check(g.dimension.equals(a.get("dimension").getAsString()),"Dimension changed");
            return g.saveKey;
        });
        if(!key.equals(saveKey)) { preview=null; saveKey=key; }
        Journal journal=new Journal(link.root,key);
        return switch(tool) {
            case "mc_focus" -> checked(true,g->g.focus(a));
            case "mc_terrain" -> checked(false,g->g.terrain(a));
            case "mc_inspect" -> checked(false,g->g.inspect(a));
            case "mc_history" -> obj("operations",journal.history());
            case "mc_preview" -> {
                preview=null;
                yield checked(true,g->plan(g,a));
            }
            case "mc_apply" -> {
                String id=a.get("id").getAsString();
                check(preview!=null && id.equals(preview.id()) && System.currentTimeMillis()<validUntil,
                    "No matching live preview. Preview again.");
                Entry op=preview; preview=null;
                yield execute(journal,op);
            }
            case "mc_verify", "mc_undo" -> {
                String id=a.get("id").getAsString();
                Entry original=checked(false,g->journal.read(id,g));
                if(tool.equals("mc_verify")) yield checked(false,g->verify(g,original));
                List<Cell> inverse=new ArrayList<>();
                for(var c:original.cells().reversed()) inverse.add(new Cell(c.pos(),c.after(),c.before()));
                yield execute(journal,new Entry(id(),id,inverse));
            }
            default -> throw new IllegalArgumentException("Unknown tool");
        };
    }
    <T> T checked(boolean write,Bridge.Action<T> action) throws Exception {
        return link.call(g->{
            check(saveKey.equals(g.saveKey),"Save or dimension changed");
            check(!write || g.player.method_68878(),"Switch to creative mode before building");
            return action.run(g);
        });
    }
    JsonObject plan(Game g,JsonObject a) throws Exception {
        String mode=a.get("mode").getAsString();
        check(mode.equals("air")||mode.equals("replace"),"Invalid mode");
        var boxes=a.getAsJsonArray("boxes");
        check(boxes.size()>=1 && boxes.size()<=8192,"Provide 1..8192 boxes");
        Map<String,class_2680> palette=new HashMap<>();
        Map<class_2338,class_2680> desired=new LinkedHashMap<>();
        int volume=0;
        int lx=Integer.MAX_VALUE,ly=lx,lz=lx,hx=Integer.MIN_VALUE,hy=hx,hz=hx;
        for(var item:boxes) {
            var b=item.getAsJsonArray();
            check(b.size()==7,"Box must be [x1,y1,z1,x2,y2,z2,state]");
            int x=number(b.get(0)),y=number(b.get(1)),z=number(b.get(2));
            int ex=number(b.get(3)),ey=number(b.get(4)),ez=number(b.get(5));
            g.checkBox(x,y,z,ex,ey,ez);
            long size=(long)(ex-x+1)*(ey-y+1)*(ez-z+1);
            check(size<=65536-volume,"Split into batches of at most 65536 blocks");
            volume+=(int)size;
            lx=Math.min(x,lx);ly=Math.min(y,ly);lz=Math.min(z,lz);
            hx=Math.max(ex,hx);hy=Math.max(ey,hy);hz=Math.max(ez,hz);
            String state=b.get(6).getAsString();
            if(!palette.containsKey(state)) palette.put(state,g.parse(state));
            var target=palette.get(state);
            for(int j=y;j<=ey;j++) for(int k=z;k<=ez;k++) for(int i=x;i<=ex;i++)
                desired.put(new class_2338(i,j,k),target);
        }
        int occupied=0,same=0,protectedCount=0,overwrites=0;
        var cells=new ArrayList<Cell>();
        Map<class_2680,Integer> materials=new LinkedHashMap<>();
        for(var item:desired.entrySet()) {
            var p=item.getKey(); var target=item.getValue();
            check(g.loaded(p.method_10263(),p.method_10260()),"Unloaded chunk at "+p+"; move closer or split your selection");
            var old=g.at(p);
            if(old==target) { same++; continue; }
            if(old.method_31709() || !g.safe(p,target)) { protectedCount++; continue; }
            if(!old.method_26215()) {
                if(mode.equals("air")) { occupied++; continue; }
                overwrites++;
            }
            cells.add(new Cell(p,old,target));
            materials.merge(target,1,Integer::sum);
        }
        preview=new Entry(id(),"",cells); validUntil=System.currentTimeMillis()+600000;
        var counts=new JsonObject();
        materials.forEach((k,v)->counts.addProperty(describe(k),v));
        return obj("id",preview.id(),"expiresInSeconds",600,"mode",mode,"from",List.of(lx,ly,lz),
            "to",List.of(hx,hy,hz),"unique",desired.size(),"changes",cells.size(),"overwrites",overwrites,
            "protected",protectedCount,"occupied",occupied,"unchanged",same,"materials",counts);
    }
    JsonObject verify(Game g,Entry entry) {
        int match=0,missing=0;
        JsonArray examples=new JsonArray();
        for(Cell c:entry.cells()) {
            var p=c.pos();
            if(!g.loaded(p.method_10263(),p.method_10260())) { missing++; continue; }
            var found=g.at(p);
            if(found==c.after()) match++;
            else if(examples.size()<12) examples.add(obj("at",List.of(p.method_10263(),p.method_10264(),p.method_10260()),
                "expected",describe(c.after()),"actual",describe(found)));
        }
        return obj("id",entry.id(),"total",entry.cells().size(),"matching",match,"unloaded",missing,
            "different",entry.cells().size()-missing-match,"examples",examples);
    }
    JsonObject execute(Journal journal,Entry entry) throws Exception {
        int n=entry.cells().size();
        if(n==0) return obj("changed",0,"skipped",0,"message","No changes");
        checked(true,g->true);
        journal.write(entry,true);
        var changed=new ArrayList<Cell>();
        String interrupted="";
        int[] cursor={0};
        try {
            while(cursor[0]<n) {
                checked(true,g->{
                    long until=System.nanoTime()+7_000_000;
                    int limit=Math.min(n,cursor[0]+1024);
                    do {
                        Cell c=entry.cells().get(cursor[0]++);
                        if(g.safe(c.pos(),c.after()) && g.at(c.pos())==c.before()
                                && g.put(c.pos(),c.after()) && g.at(c.pos())==c.after()) changed.add(c);
                    } while(cursor[0]<limit && System.nanoTime()<until);
                    return true;
                });
                if(cursor[0]<n) Thread.sleep(40);
            }
        } catch(Exception e) { interrupted=e.toString(); }
        if(!changed.isEmpty()) journal.write(new Entry(entry.id(),entry.inverseOf(),changed),false);
        else java.nio.file.Files.deleteIfExists(journal.path(entry.id(),true));
        var result=obj("changed",changed.size(),"skipped",cursor[0]-changed.size(),"remaining",n-cursor[0]);
        if(!changed.isEmpty()) result.addProperty("id",entry.id());
        if(!entry.inverseOf().isEmpty()) result.addProperty("inverseOf",entry.inverseOf());
        if(!interrupted.isEmpty()) result.addProperty("interrupted",interrupted);
        return result;
    }
}

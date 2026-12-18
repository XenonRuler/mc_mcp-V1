package mcmcp;

import com.google.gson.*;
import com.mojang.brigadier.StringReader;
import java.nio.charset.StandardCharsets;
import java.util.*;
import net.minecraft.*;
import net.minecraft.server.MinecraftServer;

/** Fabric intermediary names for 1.21.11. Only used on the integrated server thread. */
final class Game {
    final MinecraftServer server;
    final class_3222 player;
    final class_3218 world;
    final String dimension, saveKey, name, folder;
    final int min, max;
    static final Gson JSON = new GsonBuilder().disableHtmlEscaping().create();
    static JsonObject obj(Object... entries) {
        JsonObject out = new JsonObject();
        for (int i=0; i<entries.length; i+=2)
            out.add((String)entries[i], JSON.toJsonTree(entries[i+1]));
        return out;
    }
    static void check(boolean ok, String message) {
        if (!ok) throw new IllegalArgumentException(message);
    }
    static int number(JsonElement value) {
        check(value.isJsonPrimitive() && value.getAsJsonPrimitive().isNumber(), "Integer expected");
        return value.getAsBigDecimal().intValueExact();
    }
    Game(MinecraftServer s) {
        server=s;
        check(Project.owns(s) && !s.method_3860(), "Single-player only. LAN is disabled for mc_mcp.");
        var players=s.method_3760().method_14571();
        check(players.size()==1, "Waiting for the local player");
        player=players.getFirst();
        world=player.method_51469();
        check(world==s.method_30002(),"Project overworld only");
        dimension=world.method_27983().method_29177().toString();
        min=world.method_31607(); max=world.method_31600();
        name=s.method_27728().method_150();
        var root=s.method_27050(class_5218.field_24188).toAbsolutePath().normalize();
        folder=root.getFileName().toString();
        String key=root+"|"+s.method_27728().method_28057().method_28028()+"|"+dimension;
        saveKey=UUID.nameUUIDFromBytes(key.getBytes(StandardCharsets.UTF_8)).toString();
    }
    JsonObject status(String session) {
        var rules=world.method_64395();
        return obj("project",Project.name,"session",session,"world",name,
            "voidFlat",Project.isVoid(server),"flying",player.method_31549().field_7479,
            "peaceful",server.method_27728().method_207()==class_1267.field_5801,
            "weatherCycle",rules.method_76185(class_1928.field_19406),
            "mobSpawning",rules.method_76185(class_1928.field_19390),
            "raining",world.method_8419(),"thundering",world.method_8546(),"folder",folder,"dimension",dimension,
            "position",List.of(player.method_23317(),player.method_23318(),player.method_23321()),
            "yaw",player.method_36454(),"pitch",player.method_36455(),"minY",min,"maxY",max,
            "creative",player.method_68878(),"paused",server.method_54809(),"version","1.21.11",
            "maxVolume",65536,"maxBoxes",8192);
    }
    class_2680 parse(String text) throws Exception {
        check(text.length()<=512 && !text.contains("{"), "Invalid or NBT-bearing block state");
        StringReader r=new StringReader(text);
        var reg=server.method_30611().method_46762(class_7924.field_41254);
        var state=class_2259.method_41955(reg,r,false).comp_622();
        check(!r.canRead() && !state.method_31709(), "Block entities and trailing data are not supported: "+text);
        return state;
    }
    static String describe(class_2680 state) { return class_2259.method_9685(state); }
    boolean loaded(int x,int z) {
        return world.method_14178().method_12123(x>>4,z>>4);
    }
    void checkBox(int x,int y,int z,int ex,int ey,int ez) {
        check(x>=-29999984 && z>=-29999984 && ex<=29999983 && ez<=29999983 &&
            y>=min && ey<=max && x<=ex && y<=ey && z<=ez, "Invalid or out-of-world bounds");
        check(world.method_8621().method_11952(new class_2338(x,y,z)) &&
              world.method_8621().method_11952(new class_2338(ex,ey,ez)), "Outside world border");
    }
    class_2680 at(class_2338 pos) { return world.method_8320(pos); }
    boolean safe(class_2338 p, class_2680 target) {
        int x=p.method_10263(),y=p.method_10264(),z=p.method_10260();
        return loaded(x,z) && y>=min && y<=max && world.method_8621().method_11952(p) &&
            (target.method_26215() || !player.method_5829().method_1003(x,y,z,x+1,y+1,z+1));
    }
    boolean put(class_2338 p, class_2680 target) {
        // Notify clients and keep the exact block state. Avoid cascades and item drops.
        return world.method_8652(p,target,class_2248.field_31028 | class_2248.field_55740);
    }
    JsonObject focus(JsonObject a) {
        int x=number(a.get("x")),z=number(a.get("z"));
        checkBox(x,min,z,x,max,z);
        // From above the build limit even an unknown tower cannot obstruct arrival.
        int y=max+9;
        if(a.has("y")) {
            y=number(a.get("y"));
            check(y>=min && y<=max-1 && loaded(x,z),"For an unloaded target, omit y and wait for terrain");
            check(at(new class_2338(x,y,z)).method_26215() && at(new class_2338(x,y+1,z)).method_26215(),
                "Camera position is occupied");
        }
        player.method_31549().field_7479=true;
        player.method_7355();
        player.field_13987.method_14363(x+0.5,y,z+0.5,0f,70f);
        player.method_18800(0,0,0);
        return obj("position",List.of(x+0.5,y,z+0.5),"loaded",loaded(x,z),
                   "next","Check mc_terrain for unloaded columns before building");
    }
    JsonObject terrain(JsonObject a) {
        int x=number(a.get("x")),z=number(a.get("z")),w=number(a.get("width")),d=number(a.get("depth"));
        int step=number(a.get("step"));
        check(w>0 && w<=128 && d>0 && d<=128 && w*d<=4096 && step>=1 && step<=32,"Invalid sample dimensions");
        checkBox(x,min,z,Math.addExact(x,(w-1)*step),max,Math.addExact(z,(d-1)*step));
        Map<String,Integer> palette=new LinkedHashMap<>();
        var heights=new JsonArray(); var blocks=new JsonArray();
        int missing=0;
        for(int j=0;j<d;j++) {
            var hr=new JsonArray(); var br=new JsonArray();
            for(int i=0;i<w;i++) {
                int xx=x+i*step,zz=z+j*step;
                if(!loaded(xx,zz)) { hr.add(JsonNull.INSTANCE); br.add(-1); missing++; continue; }
                int y=world.method_8624(class_2902.class_2903.field_13202,xx,zz)-1;
                if(y<min) {hr.add(JsonNull.INSTANCE); br.add(-2); continue;}
                hr.add(y);
                String state=describe(at(new class_2338(xx,y,zz)));
                br.add(palette.computeIfAbsent(state,k->palette.size()));
            }
            heights.add(hr); blocks.add(br);
        }
        return obj("x",x,"z",z,"step",step,"rows","z then x","surfaceY",heights,"palette",palette.keySet(),
            "blocks",blocks,"unloaded",missing,"legend","-1 unloaded, -2 empty column");
    }
    JsonObject inspect(JsonObject a) {
        var lo=a.getAsJsonArray("from"); var hi=a.getAsJsonArray("to");
        int x=number(lo.get(0)),y=number(lo.get(1)),z=number(lo.get(2));
        int ex=number(hi.get(0)),ey=number(hi.get(1)),ez=number(hi.get(2));
        checkBox(x,y,z,ex,ey,ez);
        boolean detail=a.get("detail").getAsBoolean();
        long vol=(long)(ex-x+1)*(ey-y+1)*(ez-z+1);
        check(vol<=(detail?4096:65536),"Inspect volume too large");
        var states=new LinkedHashMap<class_2680,Integer>();
        var counts=new LinkedHashMap<String,Integer>();
        var cells=new JsonArray();
        for(int j=y;j<=ey;j++) for(int k=z;k<=ez;k++) for(int i=x;i<=ex;i++) {
            check(loaded(i,k),"Chunk is not loaded");
            var state=at(new class_2338(i,j,k));
            int id=states.computeIfAbsent(state,s->states.size());
            counts.merge(describe(state),1,Integer::sum);
            if(detail) cells.add(id);
        }
        var result=obj("from",lo,"to",hi,"volume",vol,"counts",counts);
        if(detail) {
            result.addProperty("order","y,z,x (x fastest)");
            result.add("palette",JSON.toJsonTree(counts.keySet())); result.add("cells",cells);
        }
        return result;
    }
}

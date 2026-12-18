package mcmcp;

import com.google.gson.JsonParser;
import java.nio.file.*;
import java.nio.channels.*;
import java.util.*;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.minecraft.*;
import net.minecraft.server.MinecraftServer;

/** A launcher ticket and an isolated game directory are both required. */
final class Project {
    static final String name=System.getProperty("mc_mcp.project","");
    static final String ticket=System.getProperty("mc_mcp.ticket","");
    static final Path instance=Path.of("").toAbsolutePath().normalize();
    static final Path runtime=instance.getParent().resolve("runtime");
    static final Path save=instance.resolve("saves").resolve(name).normalize();
    static final Path close=runtime.resolve(ticket+".close");
    static final boolean create=Boolean.getBoolean("mc_mcp.create");
    static FileChannel channel;
    static FileLock owner;
    static boolean started;
    static int ticks;
    static volatile boolean stopped;
    static boolean initialize() {
        if(!name.matches("[A-Za-z][A-Za-z0-9_-]{0,63}") || !ticket.matches("[a-f0-9]{32}")) return false;
        try {
            if(!instance.getFileName().toString().equals("instance") ||
               !Files.isRegularFile(instance.resolve("mc_mcp.instance"))) return false;
            var grant=JsonParser.parseString(Files.readString(runtime.resolve("launch.json"))).getAsJsonObject();
            if(!grant.get("project").getAsString().equals(name) || !grant.get("ticket").getAsString().equals(ticket)
               || grant.get("create").getAsBoolean()!=create) return false;
            channel=FileChannel.open(runtime.resolve("client.lock"),StandardOpenOption.CREATE,StandardOpenOption.WRITE);
            owner=channel.tryLock(0,1,false);
            if(owner==null) throw new IllegalStateException("mc_mcp is already running");
            if(Files.isSymbolicLink(save) || create==Files.exists(save) ||
               (!create && !Files.isRegularFile(save.resolve("level.dat"))))
                throw new IllegalStateException("Save no longer matches launch request");
        } catch(Exception e) { throw new IllegalStateException("Invalid mc_mcp launch",e); }
        ClientTickEvents.END_CLIENT_TICK.register(client->{
            if(++ticks%5!=0) return;
            if(stopped || Files.isRegularFile(close)) { client.method_1592(); return; }
            if(started || !(client.field_1755 instanceof class_442) || client.method_18506()!=null) return;
            started=true;
            var loader=client.method_41735();
            if(!create) {
                loader.method_57784(name, client::method_1592);
            } else {
                var settings=new class_1940(name,class_1934.field_9220,false,class_1267.field_5801,true,
                    new class_1928(class_7701.field_40183),class_7712.field_40260);
                loader.method_41895(name,settings,new class_5285(class_5285.method_46721(),false,false),
                    Project::dimensions,client.field_1755);
            }
        });
        ServerPlayConnectionEvents.JOIN.register((handler,sender,server)->{
            if(!owns(server) || server.method_3860()) return;
            var p=handler.field_14140;
            if(p.method_51469()!=server.method_30002()) return;
            p.method_7336(class_1934.field_9220);
            p.method_31549().field_7479=true;
            p.method_7355();
            if(create || p.method_23318() < -60 || p.method_23318() > 330)
                handler.method_14363(0.5,80.0,0.5,0.0f,20.0f);
            p.method_18800(0,0,0);
        });
        return true;
    }
    static class_7723 dimensions(class_7225.class_7874 lookup) {
        var voidBiome=lookup.method_46762(class_7924.field_41236).method_46747(class_1972.field_9473);
        // No decoration features: vanilla's void spawn platform must not be generated.
        var flat=new class_3232(Optional.of(class_6885.method_58563()),voidBiome,List.of());
        flat.method_14327().add(new class_3229(1,class_2246.field_10124));
        flat.method_14330();
        return class_5317.method_64225(lookup).method_45522(lookup,new class_2897(flat));
    }
    static boolean owns(MinecraftServer s) {
        return s instanceof class_1132 && s.method_27050(class_5218.field_24188).toAbsolutePath().normalize().equals(save)
            && name.equals(s.method_27728().method_150());
    }
    static boolean isVoid(MinecraftServer s) {
        var gen=s.method_30002().method_14178().method_12129();
        if(!(gen instanceof class_2897 flat)) return false;
        var config=flat.method_28545();
        return !s.method_27728().method_28057().method_28029() &&
               config.method_14326().method_40225(class_1972.field_9473)
               && config.method_14327().stream().allMatch(layer->layer.method_14286().method_26215());
    }
    static void configure(MinecraftServer s) {
        if(!owns(s) || !isVoid(s)) throw new IllegalStateException("Refusing non-project or non-void world");
        var w=s.method_30002();
        s.method_3776(class_1267.field_5801,true);
        var rules=w.method_64395();
        rules.method_76186(class_1928.field_19406,false,s); // advance_weather
        rules.method_76186(class_1928.field_19390,false,s); // spawn_mobs
        rules.method_76186(class_1928.field_20637,false,s); // phantoms
        rules.method_76186(class_1928.field_21831,false,s); // patrols
        rules.method_76186(class_1928.field_21832,false,s); // wandering traders
        rules.method_76186(class_1928.field_19403,0,s); // respawn radius
        w.method_27910(6000,0,false,false);
        if(create) s.method_74943(class_5217.class_12064.method_74895(w.method_27983(),new class_2338(0,80,0),0,20));
    }
}

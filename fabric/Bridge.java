package mcmcp;

import com.google.gson.*;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.minecraft.server.MinecraftServer;
import java.nio.file.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import static mcmcp.Game.*;

public final class Bridge implements ClientModInitializer {
    private Link active;
    @Override public void onInitializeClient() {
        if(!Project.initialize()) return;
        ServerLifecycleEvents.SERVER_STARTED.register(server -> {
            try {
                Project.configure(server);
                active=new Link(server,Project.runtime);
                Thread.ofPlatform().name("mc_mcp-local").daemon().start(active);
            } catch(Exception e) {
                Project.stopped=true;
                System.err.println("[mc_mcp] Cannot start: "+e);
            }
        });
        ServerLifecycleEvents.SERVER_STOPPING.register(server -> {
            if(active!=null && active.server==server) {active.live=false; active=null;}
        });
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> {
            Project.stopped=true;
            try { Files.writeString(Project.runtime.resolve(Project.ticket+".stopped"),Project.name); }
            catch(IOException e) { System.err.println("[mc_mcp] "+e); }
        });
        System.out.println("[mc_mcp] Isolated project "+Project.name);
    }
    interface Action<T> { T run(Game game) throws Exception; }
    static final class Link implements Runnable {
        final MinecraftServer server;
        final String session=Journal.id();
        final Path root,dir;
        final Operations operations=new Operations(this);
        volatile boolean live=true;
        volatile long deadline;
        Link(MinecraftServer s,Path base) { server=s; root=base; dir=root.resolve(session); }
        static void publish(Path dest,JsonObject json) throws IOException {
            Path temp=dest.resolveSibling(dest.getFileName()+".part");
            Files.writeString(temp,JSON.toJson(json));
            Files.move(temp,dest,StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);
        }
        <T> T call(Action<T> action) throws Exception {
            var future=new CompletableFuture<T>();
            long until=deadline;
            check(live && System.currentTimeMillis()<until,"Inactive session or expired request");
            server.execute(()->{
                try {
                    check(live && System.currentTimeMillis()<until,"Expired request");
                    future.complete(action.run(new Game(server)));
                } catch(Throwable e) {future.completeExceptionally(e);}
            });
            try {
                while(live) {
                    try { return future.get(250,TimeUnit.MILLISECONDS); }
                    catch(TimeoutException e) {
                        check(System.currentTimeMillis()<until,"Server timeout");
                    }
                }
                throw new IllegalStateException("World closed");
            } catch(ExecutionException e) { throw new IllegalArgumentException(e.getCause().toString()); }
        }
        void handle(Path p) throws IOException {
            String name=p.getFileName().toString();
            if(!name.matches("[a-f0-9]{32}\\.req")) return;
            Path claimed=p.resolveSibling(name+".busy");
            Files.move(p,claimed,StandardCopyOption.ATOMIC_MOVE);
            JsonObject response;
            try {
                check(Files.size(claimed)<=2097152,"Request too large");
                var request=JsonParser.parseString(Files.readString(claimed)).getAsJsonObject();
                long now=System.currentTimeMillis();
                deadline=Math.min(now+45000,request.get("deadline").getAsLong());
                check(now<deadline,"Request expired");
                response=obj("ok",true,"result",operations.run(request));
            } catch(Exception e) {response=obj("ok",false,"error",e.toString());}
            Files.deleteIfExists(claimed);
            publish(p.resolveSibling(name+".reply"),response);
        }
        public void run() {
            Path marker=root.resolve("active.json");
            try {
                Files.createDirectories(dir);
                publish(marker,obj("session",session,"pid",ProcessHandle.current().pid(),"project",Project.name,"ticket",Project.ticket));
                System.out.println("[mc_mcp] Integrated server connected");
                while(live) {
                    try(var incoming=Files.newDirectoryStream(dir,"*.req")) {
                        for(Path p:incoming) {if(live) handle(p);}
                    } catch(IOException e) { Thread.sleep(200); }
                    Thread.sleep(45);
                }
            } catch(Exception e) {System.err.println("[mc_mcp] Link stopped: "+e);}
            finally {
                try {
                    if(Files.exists(marker) && Files.readString(marker).contains(session)) Files.deleteIfExists(marker);
                    Files.deleteIfExists(dir);
                } catch(IOException ignored) {}
            }
        }
    }
}

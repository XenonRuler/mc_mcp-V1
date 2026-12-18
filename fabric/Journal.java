package mcmcp;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import java.util.stream.*;
import net.minecraft.class_2338;
import net.minecraft.class_2680;
import static mcmcp.Game.*;

/** On disk, store canonical states instead of unstable raw registry IDs. */
final class Journal {
    record Cell(class_2338 pos, class_2680 before, class_2680 after) {}
    record Entry(String id, String inverseOf, List<Cell> cells) {}
    final Path dir;
    Journal(Path root, String key) { dir=root.resolve("history").resolve(key); }
    static String id() { return UUID.randomUUID().toString(); }
    Path path(String id, boolean pending) {
        check(id.matches("[0-9a-f-]{36}"),"Invalid operation id");
        return dir.resolve(id+(pending?".pending":".gz"));
    }
    void write(Entry op,boolean pending) throws IOException {
        Files.createDirectories(dir);
        Path dest=path(op.id,pending);
        Path tmp=dir.resolve(op.id+".part");
        Map<class_2680,Integer> palette=new LinkedHashMap<>();
        for(Cell c:op.cells) {
            palette.computeIfAbsent(c.before,k->palette.size());
            palette.computeIfAbsent(c.after,k->palette.size());
        }
        try(var out=new DataOutputStream(new BufferedOutputStream(new GZIPOutputStream(Files.newOutputStream(tmp))))) {
            out.writeUTF("MCMCP1"); out.writeUTF(op.inverseOf);
            out.writeInt(op.cells.size()); out.writeInt(palette.size());
            for(var state:palette.keySet()) out.writeUTF(describe(state));
            for(Cell c:op.cells) {
                out.writeLong(c.pos.method_10063());
                out.writeInt(palette.get(c.before)); out.writeInt(palette.get(c.after));
            }
        }
        Files.move(tmp,dest,StandardCopyOption.ATOMIC_MOVE);
        if(!pending) Files.deleteIfExists(path(op.id,true));
    }
    DataInputStream stream(Path p) throws IOException {
        return new DataInputStream(new BufferedInputStream(new GZIPInputStream(Files.newInputStream(p))));
    }
    Entry read(String id,Game g) throws Exception {
        Path file=path(id,false);
        check(Files.isRegularFile(file),"No finished operation with this ID in this save and dimension");
        try(var in=stream(file)) {
            check(in.readUTF().equals("MCMCP1"),"Unknown undo format");
            String parent=in.readUTF(); int n=in.readInt(), count=in.readInt();
            check(n>=0 && n<=65536 && count>=0 && count<=2*n,"Invalid undo entry");
            var palette=new class_2680[count];
            for(int i=0;i<count;i++) palette[i]=g.parse(in.readUTF());
            List<Cell> cells=new ArrayList<>(n);
            for(int i=0;i<n;i++) cells.add(new Cell(class_2338.method_10092(in.readLong()),palette[in.readInt()],palette[in.readInt()]));
            check(in.read()==-1,"Corrupt undo entry");
            return new Entry(id,parent,cells);
        }
    }
    List<Object> history() throws IOException {
        List<Object> entries=new ArrayList<>();
        if(!Files.isDirectory(dir)) return entries;
        try(var paths=Files.list(dir)) {
            for(Path p:paths.filter(f->f.getFileName().toString().matches("[0-9a-f-]{36}\\.(gz|pending)"))
                    .sorted(Comparator.<Path>comparingLong(f->f.toFile().lastModified()).reversed())
                    .limit(30).toList()) {
                try(var in=stream(p)) {
                    if(!in.readUTF().equals("MCMCP1")) continue;
                    String name=p.getFileName().toString();
                    entries.add(obj("id",name.substring(0,36),"inverseOf",in.readUTF(),"changes",in.readInt(),
                        "finished",name.endsWith(".gz"),"time",Files.getLastModifiedTime(p).toString()));
                }
            }
        }
        return entries;
    }
}

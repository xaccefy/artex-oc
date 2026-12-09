import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import java.io.FileWriter;
import java.io.PrintWriter;

// Export every function's entry address, name, and decompiled C to a text file.
// Block format: ===FUNC <address> <name> ... ===END
public class DecompileExport extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String outPath = getScriptArgs()[0];
        DecompInterface ifc = new DecompInterface();
        ifc.openProgram(currentProgram);
        PrintWriter pw = new PrintWriter(new FileWriter(outPath));
        FunctionIterator funcs = currentProgram.getFunctionManager().getFunctions(true);
        while (funcs.hasNext() && !monitor.isCancelled()) {
            Function f = funcs.next();
            pw.println("===FUNC " + f.getEntryPoint().toString() + " " + f.getName());
            DecompileResults res = ifc.decompileFunction(f, 60, monitor);
            if (res != null && res.getDecompiledFunction() != null) {
                pw.println(res.getDecompiledFunction().getC());
            }
            pw.println("===END");
        }
        pw.close();
        ifc.dispose();
    }
}

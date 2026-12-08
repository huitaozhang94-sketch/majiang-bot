import sys, os, traceback
INT = r"D:/EDY_桌面/MAJIANG/解包/WeileMahjongBot/_internal"
sys.path.insert(0, INT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from ui.shared_state import UIControl
    from ui.control_panel import ControlPanel
    print("import OK")
    c = UIControl()
    p = ControlPanel(c)
    print("panel ok, root:", p.root, "state:", p.root.state())
    p.root.update()
    print("after update, state:", p.root.state(), "hwnd:", hex(p.root.winfo_id()))
    p.root.after(2500, p.root.destroy)
    p.run()
    print("run returned")
except Exception:
    traceback.print_exc()

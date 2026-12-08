import sys, os, traceback
INT = r"D:/EDY_桌面/MAJIANG/解包/WeileMahjongBot/_internal"
sys.path.insert(0, INT)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui"))
print("py", sys.version)
try:
    import tkinter as tk
    print("tkinter OK", tk.TkVersion)
except Exception as e:
    print("tkinter FAIL", e); traceback.print_exc(); sys.exit(1)
try:
    from shared_state import UIControl
    print("UIControl OK")
except Exception as e:
    print("UIControl FAIL", e); traceback.print_exc()
try:
    from control_panel import ControlPanel
    print("ControlPanel import OK")
    c = UIControl()
    p = ControlPanel(c)
    print("panel created, root", p.root)
    p.root.after(3000, p.root.destroy)
    p.root.mainloop()
    print("mainloop done")
except Exception:
    traceback.print_exc()

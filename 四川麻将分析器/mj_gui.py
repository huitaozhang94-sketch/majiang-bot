#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""四川麻将牌型分析器 —— 桌面版 v2

功能
  · 点击数字牌录入手牌（右键点牌删除）
  · 实时：向听数 / 听牌列表（含剩余枚数、番数）/ 最优出牌推荐 / 番型
  · 副露组数手动指定（0-4），自动推断兜底
  · 定缺建议 + 缺一门校验
  · 键盘：Backspace 撤销、Ctrl+Z 撤销、Esc 清空

运行：双击 启动.bat  或  pythonw mj_gui.py
"""
import sys
import os

# ---- Windows 高 DPI 支持：先声明 DPI 感知，避免字体被系统缩放拉模糊 ----
if sys.platform == 'win32':
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)   # per-monitor aware (Win8.1+)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()        # 旧系统回退
    except Exception:
        pass

try:
    import tkinter as tk
    from tkinter import ttk, messagebox
except ImportError:
    sys.stderr.write(
        "\n[错误] 当前 Python 缺少 tkinter，无法启动图形界面。\n\n"
        "解决办法（任选其一）：\n"
        "  1) 双击本目录的「启动.bat」，它会自动寻找带 tkinter 的 Python\n"
        "  2) 安装官方 Python（python.org 版自带 tkinter）后运行\n"
        "  3) 用命令行版：python mj_cli.py \"123万 456万 789万 123条 5条\"\n\n"
    )
    sys.exit(1)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mj_engine import (
    parse_hand, tile_name, is_hu, xiangting, meld_k_from_count,
    waits_by_discard, best_discards, calc_fan, check_dingque,
    counts_of, shanten_display, SUIT_NAMES
)

# ---- 主题（浅色）----
BG      = '#F4F6F8'
PANEL   = '#FFFFFF'
BORDER  = '#DDE2E8'
ACCENT  = '#C0392B'
GREEN   = '#1E8449'
DARK    = '#22313F'
GRAY    = '#7F8C8D'
BLUE    = '#2874A6'
FONT    = 'Microsoft YaHei UI'
SUIT_ICON = [('万', '万'), ('筒', '筒'), ('条', '条')]


class MahjongAnalyzer(tk.Tk):
    def __init__(self):
        super().__init__()
        # 按系统 DPI 校准 Tk 缩放，保证字体清晰、尺寸一致
        try:
            scale = self.winfo_fpixels('1i') / 72.0
            self.tk.call('tk', 'scaling', scale)
            self.dpi = self.winfo_fpixels('1i')
        except Exception:
            self.dpi = 96.0
        # 设计基准 96 DPI，按比例缩放像素尺寸
        self.zoom = max(1.0, self.dpi / 96.0)
        self.title('四川麻将牌型分析器 v2')
        # 目标尺寸按 DPI 缩放，但不超出屏幕可用区域
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        max_w, max_h = int(sw * 0.92), int(sh * 0.88)
        w = min(int(880 * self.zoom), max_w)
        h = min(int(700 * self.zoom), max_h)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - int(sh * 0.02))
        self.geometry(f'{w}x{h}+{x}+{y}')
        self.minsize(min(int(760 * self.zoom), max_w), min(int(600 * self.zoom), max_h))
        self.configure(bg=BG)
        self.hand = []
        self.meld_override = tk.IntVar(value=-1)  # -1 = 自动推断

        self._build_ui()
        self.update_analysis()

    def px(self, v):
        """逻辑像素 → 物理像素"""
        return int(v * self.zoom)

    # ---------------- UI ----------------
    def _build_ui(self):
        head = tk.Frame(self, bg=BG)
        head.pack(fill=tk.X, padx=18, pady=(14, 2))
        tk.Label(head, text='四川麻将牌型分析器', bg=BG, fg=ACCENT,
                 font=(FONT, 17, 'bold')).pack(side=tk.LEFT)
        tk.Label(head, text='  离线 · 零依赖 · 向听/听牌/出牌/番型', bg=BG, fg=GRAY,
                 font=(FONT, 9)).pack(side=tk.LEFT, pady=(6, 0))

        # 副露 + 定缺工具栏
        bar = tk.Frame(self, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        bar.pack(fill=tk.X, padx=18, pady=(8, 6))
        tk.Label(bar, text='副露组数', bg=PANEL, fg=DARK, font=(FONT, 10)).pack(side=tk.LEFT, padx=(12, 6), pady=6)
        for v, lab in [(-1, '自动'), (0, '0'), (1, '1'), (2, '2'), (3, '3'), (4, '4')]:
            tk.Radiobutton(bar, text=lab, variable=self.meld_override, value=v,
                           command=self.update_analysis, bg=PANEL, fg=DARK,
                           activebackground=PANEL, font=(FONT, 9),
                           selectcolor=PANEL).pack(side=tk.LEFT, padx=2)
        tk.Label(bar, text='   ', bg=PANEL).pack(side=tk.LEFT)
        tk.Button(bar, text='清空', command=self.clear_hand, bg='#ECF0F1', fg=DARK,
                  font=(FONT, 9), relief=tk.FLAT, padx=10, cursor='hand2').pack(side=tk.RIGHT, padx=(4, 12), pady=5)
        tk.Button(bar, text='撤销', command=self.undo, bg='#ECF0F1', fg=DARK,
                  font=(FONT, 9), relief=tk.FLAT, padx=10, cursor='hand2').pack(side=tk.RIGHT, padx=4, pady=5)
        tk.Button(bar, text='粘贴手牌', command=self.open_paste, bg='#ECF0F1', fg=DARK,
                  font=(FONT, 9), relief=tk.FLAT, padx=10, cursor='hand2').pack(side=tk.RIGHT, padx=4, pady=5)

        # 手牌区
        hf = tk.Frame(self, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        hf.pack(fill=tk.X, padx=18)
        tk.Label(hf, text='我的手牌', bg=PANEL, fg=DARK, font=(FONT, 10, 'bold')).pack(anchor='w', padx=12, pady=(8, 4))
        self.hand_box = tk.Frame(hf, bg=PANEL)
        self.hand_box.pack(fill=tk.X, padx=10, pady=(0, 10))

        # 选牌区
        pick = tk.Frame(self, bg=BG)
        pick.pack(fill=tk.X, padx=18, pady=(8, 4))
        self.tile_buttons = {}
        for si, (sname, icon) in enumerate(SUIT_ICON):
            row = tk.Frame(pick, bg=BG)
            row.pack(fill=tk.X, pady=2)
            tk.Label(row, text=sname, bg=BG, fg=DARK, font=(FONT, 11, 'bold'),
                     width=3, anchor='center').pack(side=tk.LEFT, padx=(2, 8))
            for num in range(1, 10):
                code = si * 9 + num - 1
                b = tk.Label(row, text=str(num), bg=PANEL, fg=DARK, font=(FONT, 14, 'bold'),
                             width=3, height=1, bd=0, highlightbackground=BORDER,
                             highlightthickness=1, cursor='hand2')
                b.pack(side=tk.LEFT, padx=2)
                b.bind('<Button-1>', lambda e, c=code: self.add_tile(c))
                b.bind('<Button-3>', lambda e, c=code: self.remove_tile(c))
                b.bind('<Enter>', lambda e, w=b: w.config(bg='#EAF2F8'))
                b.bind('<Leave>', lambda e, w=b: w.config(bg=PANEL))
                self.tile_buttons[code] = b

        # 结果框
        fs = max(10, int(11 * self.zoom))
        self.out = tk.Text(self, bg=PANEL, fg=DARK, font=('Consolas', fs), wrap=tk.WORD,
                           relief=tk.FLAT, bd=0, padx=14, pady=10,
                           highlightbackground=BORDER, highlightthickness=1)
        self.out.pack(fill=tk.BOTH, expand=True, padx=18, pady=(6, 14))
        self.out.config(state=tk.DISABLED)
        self.out.tag_config('h1', font=(FONT, fs + 1, 'bold'), foreground=DARK)
        self.out.tag_config('hu', font=(FONT, fs + 2, 'bold'), foreground=ACCENT)
        self.out.tag_config('ting', font=(FONT, fs + 2, 'bold'), foreground=GREEN)
        self.out.tag_config('rec', font=(FONT, fs + 1, 'bold'), foreground=BLUE)
        self.out.tag_config('dim', foreground=GRAY, font=('Consolas', fs - 1))
        self.out.tag_config('star', foreground=ACCENT, font=('Consolas', fs, 'bold'))

        self.bind('<BackSpace>', lambda e: self.undo())
        self.bind('<Delete>', lambda e: self.undo())
        self.bind('<Control-z>', lambda e: self.undo())
        self.bind('<Escape>', lambda e: self.clear_hand())
        self.bind('<Configure>', self._on_resize)

    def _on_resize(self, e):
        if e.widget is not self:
            return
        last = getattr(self, '_last_w', 0)
        if abs(e.width - last) > 40:
            self._last_w = e.width
            self.refresh_hand()

    # ---------------- 交互 ----------------
    def add_tile(self, code):
        if self.hand.count(code) >= 4 or len(self.hand) >= 14:
            return
        self.hand.append(code)
        self.hand.sort()
        self.update_analysis()

    def remove_tile(self, code):
        if code in self.hand:
            self.hand.remove(code)
            self.update_analysis()

    def undo(self):
        if self.hand:
            self.hand.pop()
            self.update_analysis()

    def clear_hand(self):
        self.hand = []
        self.update_analysis()

    def open_paste(self):
        w = tk.Toplevel(self)
        w.title('粘贴手牌')
        w.configure(bg=BG)
        w.geometry('520x150')
        tk.Label(w, text='支持格式：1万 2万 3条 / 123万456条 / 1w2w3w', bg=BG, fg=DARK,
                 font=(FONT, 9)).pack(pady=(12, 4))
        e = tk.Entry(w, font=(FONT, 12), width=52)
        e.pack(pady=4)
        e.focus()

        def ok(_=None):
            tiles = parse_hand(e.get())
            if not tiles:
                messagebox.showwarning('提示', '没能识别出牌，请检查格式', parent=w)
                return
            self.hand = sorted(tiles[:14])
            w.destroy()
            self.update_analysis()

        tk.Button(w, text='确定', command=ok, bg=ACCENT, fg='white', font=(FONT, 10),
                  relief=tk.FLAT, padx=18, cursor='hand2').pack(pady=6)
        e.bind('<Return>', ok)

    # ---------------- 分析 ----------------
    def cur_meld_k(self, n):
        v = self.meld_override.get()
        if v >= 0:
            return v
        return meld_k_from_count(n)

    def refresh_hand(self):
        """手牌用小卡片渲染（像素级固定尺寸，保证不溢出）"""
        for w in self.hand_box.winfo_children():
            w.destroy()
        if not self.hand:
            tk.Label(self.hand_box, text='点击下方数字牌录入，右键点击牌可删除', bg=PANEL, fg=GRAY,
                     font=(FONT, 10)).pack(anchor='w', padx=4, pady=6)
            return
        ww = self.winfo_width()
        if ww < 100:            # 首次渲染尚未布局，用设计宽度
            ww = 880
        avail = ww - self.px(72)
        CW, CH, GAP = self.px(46), self.px(48), self.px(3)
        per_row = max(1, min(14, int(avail // (CW + GAP * 2))))
        rowf = None
        for i, code in enumerate(self.hand):
            if i % per_row == 0:
                rowf = tk.Frame(self.hand_box, bg=PANEL)
                rowf.pack(anchor='w', pady=(1, 1))
            suit, num = code // 9, code % 9 + 1
            color = ACCENT if suit == 2 else (GREEN if suit == 1 else DARK)
            card = tk.Frame(rowf, bg='#FDFEFE', width=CW, height=CH,
                            highlightbackground=color, highlightthickness=2)
            card.pack(side=tk.LEFT, padx=GAP)
            card.pack_propagate(False)
            tk.Label(card, text=str(num), bg='#FDFEFE', fg=color,
                     font=(FONT, 13, 'bold')).pack(pady=(3, 0))
            tk.Label(card, text=SUIT_NAMES[suit], bg='#FDFEFE', fg=color,
                     font=(FONT, 7)).pack()
        # 牌按钮反馈：已用满 4 张置灰，已用显示角标
        for code, btn in self.tile_buttons.items():
            used = self.hand.count(code)
            if used >= 4:
                btn.config(bg='#EAECEE', fg='#BDC3C7')
            elif used:
                btn.config(bg='#FEF5E7', fg=ACCENT)
            else:
                btn.config(bg=PANEL, fg=DARK)

    def update_analysis(self):
        # 手牌显示
        self.refresh_hand()

        box = self.out
        box.config(state=tk.NORMAL)
        box.delete('1.0', tk.END)
        w = lambda s, tag=None: box.insert(tk.END, s, tag)

        n = len(self.hand)
        if n == 0:
            w('录入手牌后自动分析。\n\n', 'h1')
            w('· 13 张 → 听牌分析：听哪些牌、各剩几张、什么番型\n'
              '· 14 张 → 出牌推荐：打哪张最优（按向听→进张数→听牌数排序）\n'
              '· 少于 13 张 → 按副露组数补齐计算向听\n'
              '· 右上可手动指定副露组数，也可「粘贴手牌」批量录入\n', 'dim')
            box.config(state=tk.DISABLED)
            return

        k = self.cur_meld_k(n)
        total = n + 3 * k
        cnt = counts_of(self.hand)

        # 头部
        w(f'手牌 {n} 张', 'h1')
        w(f'   副露 {k} 组   ·   合计 {total} 张\n\n', 'dim')
        if total not in (13, 14):
            w(f'⚠ 合计 {total} 张不是合法牌数（应为 13 或 14）。\n'
              f'   请调整副露组数或手牌张数。\n', 'h1')
            box.config(state=tk.DISABLED)
            return

        # 花色 + 定缺
        dq = check_dingque(self.hand)
        sc = dq['suit_counts']
        w(f"花色   万 {sc['万']}   筒 {sc['筒']}   条 {sc['条']}    ")
        if dq['suit_kinds'] < 3:
            w(f"（已缺一门 ✓）\n", 'ting')
        else:
            w(f"（三门齐全，需定缺）\n")
        w(f"定缺建议   {dq['suggest']}    ")
        if dq['suit_kinds'] >= 3:
            w(f"→ 打光该花色共 {sc[dq['suggest']]} 张\n", 'dim')
        else:
            w('\n', 'dim')
        w('\n')

        # 胡牌 / 向听
        if total == 14 and is_hu(self.hand, k):
            w('★ 已经胡牌\n\n', 'hu')
        elif total == 13:
            xt = xiangting(self.hand, k)
            if xt == 0:
                w('★ 听牌（0 向听）\n\n', 'ting')
            else:
                w(f'向听   {xt} 向听（还差 {xt} 张进听）\n\n', 'h1')
        else:
            # 14 张：看打牌后的最优向听
            opts0 = best_discards(self.hand, k)
            best_after = opts0[0]['xiangting_after'] if opts0 else xiangting(self.hand, k)
            if best_after == 0:
                w(f'向听   出牌后即可听牌（最优打后 0 向听）\n\n', 'ting')
            else:
                w(f'向听   出牌后 {best_after} 向听\n\n', 'h1')

        # 13 张：听牌明细
        if total == 13:
            waits = waits_by_discard(self.hand, k).get(-1, [])
            if waits:
                w(f'听牌 {len(waits)} 种\n', 'rec')
                for t in waits:
                    remain = 4 - cnt[t]
                    h14 = sorted(self.hand + [t])
                    fan = calc_fan(h14, k)
                    w(f"   {tile_name(t)}\t剩 {remain} 枚\t{fan['fan']} 番  [{fan['name']}]\n")
                w('\n')

        # 14 张：出牌推荐
        if total == 14 and not is_hu(self.hand, k):
            opts = best_discards(self.hand, k)
            w('出牌推荐\n', 'rec')
            shown = 0
            for o in opts:
                if shown >= 6:
                    break
                mark = '★' if shown == 0 else '  '
                tag = 'star' if shown == 0 else None
                line = f" {mark} 打 {o['tile_name']}\t→ 向听 {o['xiangting_after']}"
                if o['n_ting']:
                    line += f"   听 {o['n_ting']} 种 ({', '.join(o['ting_tiles'][:8])})"
                    if o['fan_after']:
                        line += f"   {o['fan_after']}"
                elif o['ukeire']:
                    line += f"   进张 {o['ukeire']} 张"
                w(line + '\n', tag)
                shown += 1
            w('   （排序：向听最少 → 听牌最多 → 进张最多）\n\n', 'dim')

        # 番型
        fan = calc_fan(self.hand, k)
        mq = '门清' if k == 0 else f'副露{k}组'
        if total == 14:
            w(f"当前牌型   {fan['name']}   {fan['fan']} 番   （{mq}）\n", 'h1')
        else:
            w(f"牌型倾向   {fan['name']}   （{mq}，13 张未成胡）\n", 'h1')
        dec = fan.get('decomp')
        if dec and dec.get('melds'):
            parts = []
            for kind, start in sorted(dec['melds'], key=lambda x: x[1]):
                if kind == '刻':
                    parts.append(tile_name(start) + '刻')
                else:
                    parts.append(tile_name(start) + tile_name(start + 1) + tile_name(start + 2))
            w(f"拆解   {' + '.join(parts)} + {dec['pair']} 作将\n", 'dim')

        box.config(state=tk.DISABLED)


if __name__ == '__main__':
    MahjongAnalyzer().mainloop()
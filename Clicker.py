import tkinter as tk
from tkinter import messagebox, filedialog, simpledialog
import pyautogui
import cv2
import numpy as np
import threading
import time
import os
import sys
import subprocess
import ctypes
import json
import shutil
import platform  # 新增：用于判断操作系统

# 全局字体配置 ---
FONT_CN = ("宋体", 10)


# 资源路径处理函数 (用于打包) ---
def resource_path(relative_path):
    """ 获取资源绝对路径，兼容 PyInstaller 打包 """
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


# 获取系统用户数据目录 ---
def get_app_data_dir():
    """获取系统用户数据目录，兼容 Windows, macOS, Linux"""
    app_name = "ClickerApp"  # 你的应用名称，用于创建独立文件夹
    system = platform.system()

    if system == 'Windows':
        base_dir = os.environ.get('LOCALAPPDATA', os.path.expanduser('~'))
    elif system == 'Darwin':
        base_dir = os.path.expanduser('~/Library/Application Support')
    else:
        base_dir = os.path.expanduser('~/.local/share')

    app_dir = os.path.join(base_dir, app_name)
    return app_dir


# 配置文件和截图目录指向用户数据文件夹 ---
DATA_DIR = get_app_data_dir()
CONFIG_FILE = os.path.join(DATA_DIR, "button_config.json")
CAPTURED_DIR = os.path.join(DATA_DIR, "captured_buttons")

# 确保目录存在
os.makedirs(CAPTURED_DIR, exist_ok=True)


def cv_imread(file_path):
    """兼容中文路径的图片读取函数"""
    return cv2.imdecode(np.fromfile(file_path, dtype=np.uint8), -1)


class SettingsWindow:
    def __init__(self, parent, app):
        self.top = tk.Toplevel(parent)
        self.top.title("任务流程")
        self.top.geometry("600x500")
        self.top.resizable(False, False)
        self.app = app

        self.top.transient(parent)
        self.top.grab_set()

        try:
            self.top.iconbitmap(resource_path('Mouse.ico'))
        except:
            pass

        self.buttons_data = list(app.custom_buttons)
        self.clipboard_data = None

        list_container = tk.Frame(self.top)
        list_container.pack(pady=10, fill=tk.BOTH, expand=True, padx=10)

        left_frame = tk.Frame(list_container)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.listbox = tk.Listbox(left_frame, width=40, height=15, font=FONT_CN)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = tk.Scrollbar(left_frame, orient=tk.VERTICAL, command=self.listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.config(yscrollcommand=scrollbar.set)

        self.listbox.bind("<Double-Button-1>", self.toggle_scroll)

        right_btn_frame = tk.Frame(list_container)
        right_btn_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))

        tk.Button(right_btn_frame, text="上 移", command=self.move_up, font=FONT_CN, width=8, height=1).pack(
            side=tk.TOP, pady=3)
        tk.Button(right_btn_frame, text="下 移", command=self.move_down, font=FONT_CN, width=8, height=1).pack(
            side=tk.TOP, pady=3)
        tk.Button(right_btn_frame, text="删 除", command=self.delete_image, font=FONT_CN, width=8, height=1).pack(
            side=tk.TOP, pady=3)
        tk.Button(right_btn_frame, text="复 制", command=self.copy_item, font=FONT_CN, width=8, height=1).pack(
            side=tk.TOP, pady=3)
        tk.Button(right_btn_frame, text="粘 贴", command=self.paste_item, font=FONT_CN, width=8, height=1).pack(
            side=tk.TOP, pady=3)
        tk.Button(right_btn_frame, text="重命名", command=lambda: self.rename_item(None), font=FONT_CN, width=8,
                  height=1).pack(side=tk.TOP, pady=3)
        tk.Button(right_btn_frame, text="修改阈值", command=self.edit_threshold, font=FONT_CN, width=8, height=1).pack(
            side=tk.TOP, pady=3)

        add_frame = tk.Frame(self.top)
        add_frame.pack(pady=5)

        tk.Label(add_frame, text="目标类型:", font=FONT_CN).pack(side=tk.LEFT, padx=5)
        self.btn_type_var = tk.StringVar(value="click")
        tk.Radiobutton(add_frame, text="点击目标 (自动点击)", variable=self.btn_type_var, value="click",
                       font=FONT_CN).pack(side=tk.LEFT, padx=5)
        tk.Radiobutton(add_frame, text="信号目标 (触发下一点击)", variable=self.btn_type_var, value="signal",
                       font=FONT_CN).pack(side=tk.LEFT, padx=5)

        btn_frame = tk.Frame(self.top)
        btn_frame.pack(pady=5)

        tk.Button(btn_frame, text="添加本地目标图片", command=self.add_image, font=FONT_CN, width=16, height=1).pack(
            side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="截取屏幕目标图片", command=self.capture_screen, font=FONT_CN, width=16,
                  height=1).pack(side=tk.LEFT, padx=5)

        save_close_frame = tk.Frame(self.top)
        save_close_frame.pack(pady=(15, 20))

        tk.Button(save_close_frame, text="保 存", font=FONT_CN, command=self.save_config, width=10, height=1).pack(
            side=tk.LEFT, padx=15, pady=5)
        tk.Button(save_close_frame, text="关 闭", font=FONT_CN, command=self.close_window, width=10, height=1).pack(
            side=tk.LEFT, padx=15, pady=5)

        self.refresh_listbox()

    def refresh_listbox(self):
        self.listbox.delete(0, tk.END)
        for idx, item in enumerate(self.buttons_data):
            btn_type_str = "信号[触发]" if item.get('type') == 'signal' else "点击[执行]"
            scroll_str = "滚屏:是" if item.get('scroll', True) else "滚屏:否"
            display_text = f"[{idx + 1}] 类型: {btn_type_str} | 名称: {item['name']} | 阈值: {item.get('threshold', 0.8)} | {scroll_str}"
            self.listbox.insert(tk.END, display_text)

    def toggle_scroll(self, event):
        idx = self.listbox.nearest(event.y)
        if idx < 0 or idx >= len(self.buttons_data): return
        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(idx)
        current_scroll = self.buttons_data[idx].get('scroll', True)
        self.buttons_data[idx]['scroll'] = not current_scroll
        self.refresh_listbox()
        self.listbox.selection_set(idx)
        status_str = "开启" if not current_scroll else "关闭"
        self.app.log(f"目标【{self.buttons_data[idx]['name']}】滚屏寻找已{status_str}")

    def edit_threshold(self):
        selected = self.listbox.curselection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要修改阈值的项")
            return
        idx = selected[0]
        old_threshold = self.buttons_data[idx].get('threshold', 0.8)

        def set_dialog_icon():
            for widget in self.top.winfo_children():
                if isinstance(widget, tk.Toplevel) and widget.title() == "修改阈值":
                    try:
                        widget.iconbitmap(resource_path('Mouse.ico'))
                    except:
                        pass
                    break

        self.top.after(10, set_dialog_icon)
        new_threshold_str = simpledialog.askstring("修改阈值", "请输入新的识别阈值 (0.0 ~ 1.0之间，越小越容易识别):",
                                                   initialvalue=str(old_threshold), parent=self.top)

        if new_threshold_str is not None:
            try:
                new_threshold = float(new_threshold_str)
                if 0.0 < new_threshold <= 1.0:
                    self.buttons_data[idx]['threshold'] = new_threshold
                    self.refresh_listbox()
                    self.app.log(
                        f"目标【{self.buttons_data[idx]['name']}】阈值已修改: {old_threshold} -> {new_threshold}")
                else:
                    messagebox.showerror("错误", "阈值必须在 0.0 到 1.0 之间！")
            except ValueError:
                messagebox.showerror("错误", "请输入有效的数字！")

    def add_image(self, img_path=None, btn_name=None):
        if not img_path:
            img_path = filedialog.askopenfilename(title="选择目标图片",
                                                  filetypes=[("PNG Images", "*.png"), ("JPEG Images", "*.jpg"),
                                                             ("All Files", "*.*")])
        if img_path:
            if not btn_name:
                btn_name = os.path.splitext(os.path.basename(img_path))[0]
            btn_type = self.btn_type_var.get()
            default_scroll = False if btn_type == 'signal' else True
            self.buttons_data.append(
                {"name": btn_name, "path": img_path, "threshold": 0.8, "type": btn_type, "scroll": default_scroll})
            self.refresh_listbox()

    def capture_screen(self):
        self.top.withdraw()
        self.app.root.withdraw()
        time.sleep(0.5)
        try:
            screenshot = pyautogui.screenshot()
            self.top.deiconify()
            self.app.root.deiconify()
            CropWindow(self.top, screenshot, self.on_crop_finish)
        except Exception as e:
            self.top.deiconify()
            self.app.root.deiconify()
            messagebox.showerror("错误", f"截图失败: {e}")

    def on_crop_finish(self, crop_img, save_path):
        cv2.imencode('.png', crop_img)[1].tofile(save_path)
        default_name = os.path.splitext(os.path.basename(save_path))[0]

        def set_dialog_icon():
            for widget in self.top.winfo_children():
                if isinstance(widget, tk.Toplevel) and widget.title() == "目标命名":
                    try:
                        widget.iconbitmap(resource_path('Mouse.ico'))
                    except:
                        pass
                    break

        self.top.after(10, set_dialog_icon)
        user_name = simpledialog.askstring("目标命名", "请为截取的目标输入名称:", initialvalue=default_name,
                                           parent=self.top)
        final_name = user_name if user_name else default_name
        self.add_image(save_path, final_name)

    def delete_image(self):
        selected = self.listbox.curselection()
        if selected:
            del self.buttons_data[selected[0]]
            self.refresh_listbox()
        else:
            messagebox.showwarning("提示", "请先选择要删除的项")

    def move_up(self):
        selected = self.listbox.curselection()
        if selected and selected[0] > 0:
            idx = selected[0]
            self.buttons_data[idx], self.buttons_data[idx - 1] = self.buttons_data[idx - 1], self.buttons_data[idx]
            self.refresh_listbox()
            self.listbox.selection_set(idx - 1)

    def move_down(self):
        selected = self.listbox.curselection()
        if selected and selected[0] < len(self.buttons_data) - 1:
            idx = selected[0]
            self.buttons_data[idx], self.buttons_data[idx + 1] = self.buttons_data[idx + 1], self.buttons_data[idx]
            self.refresh_listbox()
            self.listbox.selection_set(idx + 1)

    def copy_item(self):
        selected = self.listbox.curselection()
        if selected:
            import copy
            self.clipboard_data = copy.deepcopy(self.buttons_data[selected[0]])
            self.app.log(f"已复制目标: {self.clipboard_data['name']}")
        else:
            messagebox.showwarning("提示", "请先选择要复制的项")

    def paste_item(self):
        if not self.clipboard_data:
            messagebox.showwarning("提示", "剪贴板为空，请先复制一个目标")
            return
        original_path = self.clipboard_data.get('path')
        if not os.path.exists(original_path):
            messagebox.showerror("错误", f"源图片文件不存在: {original_path}\n可能已被移动或删除，无法粘贴。")
            return

        if not os.path.exists(CAPTURED_DIR):
            os.makedirs(CAPTURED_DIR)

        timestamp = int(time.time() * 1000)
        _, ext = os.path.splitext(original_path)
        new_filename = f"pasted_{timestamp}{ext}"
        new_path = os.path.join(CAPTURED_DIR, new_filename)

        try:
            shutil.copy2(original_path, new_path)
        except Exception as e:
            messagebox.showerror("错误", f"复制图片文件失败: {e}")
            return

        import copy
        new_btn_data = copy.deepcopy(self.clipboard_data)
        new_btn_data['path'] = new_path
        new_btn_data['name'] = f"{self.clipboard_data['name']}_副本"
        self.buttons_data.append(new_btn_data)
        self.refresh_listbox()
        self.app.log(f"已粘贴目标: {new_btn_data['name']}")

    def rename_item(self, event):
        if event:
            idx = self.listbox.nearest(event.y)
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(idx)
        else:
            selected = self.listbox.curselection()
            if not selected:
                messagebox.showwarning("提示", "请先选择要重命名的项")
                return
            idx = selected[0]
        old_name = self.buttons_data[idx]['name']

        def set_dialog_icon():
            for widget in self.top.winfo_children():
                if isinstance(widget, tk.Toplevel) and widget.title() == "重命名":
                    try:
                        widget.iconbitmap(resource_path('Mouse.ico'))
                    except:
                        pass
                    break

        self.top.after(10, set_dialog_icon)
        new_name = simpledialog.askstring("重命名", "请输入新的名称:", initialvalue=old_name, parent=self.top)
        if new_name and new_name.strip():
            self.buttons_data[idx]['name'] = new_name.strip()
            self.refresh_listbox()
            self.app.log(f"目标已重命名: {old_name} -> {new_name}")

    def save_config(self):
        if not self.buttons_data:
            if not messagebox.askyesno("提示", "当前未设置任何目标图片，确定要保存吗？"):
                return
        self.app.custom_buttons = list(self.buttons_data)
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.app.custom_buttons, f, ensure_ascii=False, indent=4)
            self.app.log("设置已保存")
            self.app.check_custom_images()
            messagebox.showinfo("提示", "设置保存成功！")
        except Exception as e:
            messagebox.showerror("错误", f"保存配置失败: {e}")

    def close_window(self):
        self.top.destroy()


class CropWindow:
    def __init__(self, parent, screenshot, callback):
        self.top = tk.Toplevel(parent)
        self.top.title("框选目标区域 (按 ESC 取消)")
        self.callback = callback
        try:
            self.top.iconbitmap(resource_path('Mouse.ico'))
        except:
            pass

        self.screenshot_np = np.array(screenshot)
        self.screenshot_cv2 = cv2.cvtColor(self.screenshot_np, cv2.COLOR_RGB2BGR)

        screen_width = self.top.winfo_screenwidth()
        screen_height = self.top.winfo_screenheight()
        self.top.geometry(f"{screen_width}x{screen_height}+0+0")
        self.top.overrideredirect(True)

        from PIL import ImageTk, Image
        self.tk_img = ImageTk.PhotoImage(image=Image.fromarray(self.screenshot_np))

        self.canvas = tk.Canvas(self.top, cursor="cross")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.create_image(0, 0, anchor=tk.NW, image=self.tk_img)

        self.start_x = None
        self.start_y = None
        self.rect = None

        self.canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_move)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        self.top.bind("<Escape>", lambda e: self.top.destroy())

    def on_mouse_down(self, event):
        self.start_x = event.x
        self.start_y = event.y
        if self.rect:
            self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(self.start_x, self.start_y, self.start_x, self.start_y, outline='red',
                                                 width=2)

    def on_mouse_move(self, event):
        if self.rect:
            self.canvas.coords(self.rect, self.start_x, self.start_y, event.x, event.y)

    def on_mouse_up(self, event):
        end_x, end_y = event.x, event.y
        x1 = min(self.start_x, end_x)
        y1 = min(self.start_y, end_y)
        x2 = max(self.start_x, end_x)
        y2 = max(self.start_y, end_y)

        if x2 - x1 < 5 or y2 - y1 < 5:
            self.top.destroy()
            return

        crop_img = self.screenshot_cv2[y1:y2, x1:x2]

        if not os.path.exists(CAPTURED_DIR):
            os.makedirs(CAPTURED_DIR)

        timestamp = int(time.time() * 1000)
        save_path = os.path.join(CAPTURED_DIR, f"btn_{timestamp}.png")

        self.top.destroy()
        self.callback(crop_img, save_path)


class VideoAutoClicker:
    def __init__(self, root):
        self.root = root
        self.root.title("Clicker")
        self.root.geometry("600x500")
        self.root.resizable(False, False)

        try:
            self.root.iconbitmap(resource_path('Mouse.ico'))
        except:
            pass

        self.is_running = False
        self.thread = None
        self.keep_alive_thread = None  # 保活唤醒线程
        self.original_screensaver_state = None
        self.custom_buttons = []
        self.templates_cache = {}

        self.load_config()
        self.check_custom_images()

        self.create_menu()
        self.create_widgets()

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    self.custom_buttons = json.load(f)
                    for btn in self.custom_buttons:
                        if 'type' not in btn: btn['type'] = 'click'
                        if 'threshold' not in btn: btn['threshold'] = 0.8
                        if 'scroll' not in btn: btn['scroll'] = False if btn.get('type') == 'signal' else True
            except:
                self.custom_buttons = []

    def check_custom_images(self):
        self.images_ready = True
        missing = []
        for btn in self.custom_buttons:
            if not os.path.exists(btn['path']):
                missing.append(btn['name'])
                self.images_ready = False
        if missing and hasattr(self, 'label_info'):
            self.label_info.config(text=f"错误: 缺少图片文件: {', '.join(missing)}", fg="red")
        elif hasattr(self, 'label_info'):
            self.label_info.config(text=f"已加载 {len(self.custom_buttons)} 个自定义目标", fg="green")

    def show_about(self):
        about_text = (
            "Clicker\n"
            "版本: 1.0\n"
            "作者: Jimmy\n"
            "邮箱: 20428620@qq.com\n"
            "日期: 2026-6-11\n"
            "描述: 这是一个监视屏幕并自动识别和点击预先设定的目标的小工具。"
        )
        # 弹出信息提示框
        messagebox.showinfo("关于", about_text)

    def create_menu(self):
        menubar = tk.Menu(self.root, font=FONT_CN)
        settings_menu = tk.Menu(menubar, tearoff=0, font=FONT_CN)
        about_menu = tk.Menu(menubar, tearoff=0, font=FONT_CN)
        settings_menu.add_command(label="任务流程", command=self.open_settings)
        about_menu.add_command(label="关于", command=self.show_about,accelerator='F1')
        menubar.add_cascade(label="设置", menu=settings_menu)
        menubar.add_cascade(label="关于", menu=about_menu)
        self.root.config(menu=menubar)
        self.root.bind('<F1>', lambda event: self.show_about())

    def open_settings(self):
        if self.is_running:
            messagebox.showwarning("警告", "请先停止监视再修改设置！")
            return
        SettingsWindow(self.root, self)

    def create_widgets(self):
        status_text = f"已加载 {len(self.custom_buttons)} 个自定义目标" if self.custom_buttons else "请点击【设置】添加需要处理的目标"
        color = "green" if self.custom_buttons else "black"
        self.label_info = tk.Label(self.root, text=status_text, fg=color, wraplength=550, font=FONT_CN)
        self.label_info.pack(pady=10)

        self.label_status = tk.Label(self.root, text="状态: 已停止", font=FONT_CN)
        self.label_status.pack(pady=10)

        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=10)

        self.btn_start = tk.Button(btn_frame, text="开始监视", command=self.start_monitoring, bg="#4CAF50", fg="white",
                                   width=12, height=1, font=FONT_CN)
        self.btn_start.pack(side=tk.LEFT, padx=10)

        self.btn_stop = tk.Button(btn_frame, text="停止监视", command=self.stop_monitoring, bg="#f44336", fg="white",
                                  width=12, height=1, state=tk.DISABLED, font=FONT_CN)
        self.btn_stop.pack(side=tk.LEFT, padx=10)

        log_frame = tk.Frame(self.root)
        log_frame.pack(pady=10, expand=True)

        v_scrollbar = tk.Scrollbar(log_frame, orient=tk.VERTICAL)
        v_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        h_scrollbar = tk.Scrollbar(log_frame, orient=tk.HORIZONTAL)
        h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)

        self.log_text = tk.Text(log_frame, height=18, width=60, state=tk.DISABLED, wrap=tk.NONE,
                                yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set, font=FONT_CN)
        self.log_text.pack(side=tk.LEFT, expand=True)

        v_scrollbar.config(command=self.log_text.yview)
        h_scrollbar.config(command=self.log_text.xview)

    def log(self, message):
        timestamp = time.strftime("%H:%M:%S", time.localtime())
        full_msg = f"[{timestamp}] {message}\n"
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, full_msg)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def update_status(self, text):
        self.label_status.config(text=text)

    def load_templates(self):
        self.templates_cache.clear()
        for btn in self.custom_buttons:
            path = btn['path']
            if os.path.exists(path):
                template = cv_imread(path)
                if template is not None:
                    self.templates_cache[path] = template
                else:
                    self.log(f"警告: 无法解码图片 {path}")
            else:
                self.log(f"警告: 图片不存在 {path}")

    def find_image_on_screen(self, image_path, threshold=0.8):
        try:
            template = self.templates_cache.get(image_path)
            if template is None: return None

            screen = pyautogui.screenshot()
            screen_np = np.array(screen)
            screen_bgr = cv2.cvtColor(screen_np, cv2.COLOR_RGB2BGR)

            result = cv2.matchTemplate(screen_bgr, template, cv2.TM_CCOEFF_NORMED)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)

            if max_val >= threshold:
                h, w = template.shape[:2]
                center_x = int(max_loc[0] + w / 2)
                center_y = int(max_loc[1] + h / 2)
                return (center_x, center_y)
            return None
        except Exception as e:
            print(f"识别错误: {e}")
            return None

    def scroll_and_find(self, btn_name, btn_path, threshold):
        max_scrolls = 40
        scroll_step = -25
        for i in range(max_scrolls):
            if not self.is_running: return None
            pos = self.find_image_on_screen(btn_path, threshold)
            if pos: return pos
            self.root.after(0, lambda n=btn_name, idx=i: self.log(f"未找到【{n}】，向下滚动... ({idx + 1})"))
            pyautogui.scroll(scroll_step)
            time.sleep(0.5)
        self.root.after(0, lambda n=btn_name: messagebox.showerror("查找失败",
                                                                   f"已滚动到底部，仍未找到目标【{n}】！\n请检查目标图片或页面状态。"))
        self.stop_monitoring()
        return None

    # 防止黑屏与自动唤醒的后台线程逻辑
    def keep_alive_and_wake_loop(self):
        """定时向系统发送活动信号，阻止黑屏并在黑屏时尝试唤醒"""
        while self.is_running:
            if sys.platform == 'win32':
                try:
                    # 1. 模拟一次极其微小的鼠标移动（通常不可见，仅1像素的往复），重置系统息屏倒计时
                    # 即使屏幕已经黑屏，这也会被Windows识别为用户输入，从而瞬间点亮屏幕
                    current_x, current_y = pyautogui.position()
                    pyautogui.moveTo(current_x + 1, current_y)
                    pyautogui.moveTo(current_x, current_y)

                    # 2. 调用底层API通知系统持续唤醒状态
                    ES_SYSTEM_REQUIRED = 0x00000001
                    ES_DISPLAY_REQUIRED = 0x00000002
                    ES_CONTINUOUS = 0x80000000
                    ctypes.windll.kernel32.SetThreadExecutionState(
                        ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
                except:
                    pass
            time.sleep(10)  # 每10秒保活一次，足以打断绝大多数系统的息屏周期

    def monitoring_loop(self):
        if not self.custom_buttons:
            self.root.after(0, lambda: self.log("错误: 未设置任何目标图片！"))
            self.stop_monitoring()
            return

        while self.is_running:
            try:
                for idx, btn_info in enumerate(self.custom_buttons):
                    if not self.is_running: break
                    btn_name = btn_info['name']
                    btn_path = btn_info['path']
                    btn_type = btn_info.get('type', 'click')
                    threshold = btn_info.get('threshold', 0.8)
                    need_scroll = btn_info.get('scroll', True)

                    if btn_type == 'signal':
                        self.root.after(0, lambda n=btn_name: self.update_status(f"状态: 等待信号【{n}】..."))
                        self.root.after(0, lambda n=btn_name: self.log(f"等待信号【{n}】出现..."))
                        while self.is_running:
                            pos = self.find_image_on_screen(btn_path, threshold)
                            if pos:
                                self.root.after(0, lambda n=btn_name: self.log(f">>> 检测到信号【{n}】"))
                                break
                            if need_scroll:
                                pyautogui.scroll(-25)
                                time.sleep(0.5)
                            else:
                                time.sleep(1)

                        if self.is_running and idx + 1 < len(self.custom_buttons):
                            next_btn = self.custom_buttons[idx + 1]
                            if next_btn.get('type') == 'click':
                                next_name = next_btn['name']
                                next_path = next_btn['path']
                                next_threshold = next_btn.get('threshold', 0.8)
                                next_need_scroll = next_btn.get('scroll', True)

                                self.root.after(0, lambda n=next_name: self.update_status(
                                    f"状态: 信号已出现，寻找点击【{n}】..."))
                                self.root.after(0, lambda n=next_name: self.log(f"信号触发，寻找点击目标【{n}】..."))

                                if next_need_scroll:
                                    click_pos = self.scroll_and_find(next_name, next_path, next_threshold)
                                else:
                                    click_pos = self.find_image_on_screen(next_path, next_threshold)
                                    if not click_pos:
                                        self.root.after(0, lambda n=next_name: self.log(f"当前屏幕未找到【{n}】"))
                                        click_pos = None

                                if click_pos:
                                    pyautogui.click(click_pos[0], click_pos[1])
                                    self.root.after(0, lambda n=next_name: self.log(f">>> 已点击【{n}】"))
                                    time.sleep(1.5)
                            else:
                                self.root.after(0, self.log("警告: 信号目标后未紧跟点击目标！"))
                        continue

                    elif btn_type == 'click':
                        if idx > 0 and self.custom_buttons[idx - 1].get('type') == 'signal':
                            continue

                        self.root.after(0, lambda n=btn_name: self.update_status(f"状态: 寻找点击【{n}】..."))
                        self.root.after(0, lambda n=btn_name: self.log(f"寻找点击目标【{n}】..."))

                        if need_scroll:
                            click_pos = self.scroll_and_find(btn_name, btn_path, threshold)
                        else:
                            click_pos = self.find_image_on_screen(btn_path, threshold)
                            if not click_pos:
                                self.root.after(0, lambda n=btn_name: self.log(f"当前屏幕未找到【{n}】"))

                        if click_pos:
                            pyautogui.click(click_pos[0], click_pos[1])
                            self.root.after(0, lambda n=btn_name: self.log(f">>> 找到并点击【{n}】"))
                            time.sleep(1.5)

            except Exception as e:
                self.log(f"运行出错: {e}")
                self.stop_monitoring()

        self.root.after(0, lambda: self.update_status("状态: 已停止"))

    def start_monitoring(self):
        if not self.custom_buttons:
            messagebox.showerror("错误", "请先在【设置】中添加需要处理的目标图片！")
            return

        if not self.is_running:
            self.is_running = True
            self.btn_start.config(state=tk.DISABLED)
            self.btn_stop.config(state=tk.NORMAL)
            self.log("=== 任务开始 ===")
            self.load_templates()

            try:
                if sys.platform == 'win32':
                    subprocess.run(['powercfg', '/change', 'monitor-timeout-ac', '0'], check=True, shell=True)
                    subprocess.run(['powercfg', '/change', 'standby-timeout-ac', '0'], check=True, shell=True)
                    self.log("已阻止系统休眠、黑屏和屏保")

                    SPI_GETSCREENSAVEACTIVE = 0x0010
                    SPI_SETSCREENSAVEACTIVE = 0x0011
                    current_state = ctypes.c_int(0)
                    ctypes.windll.user32.SystemParametersInfoW(SPI_GETSCREENSAVEACTIVE, 0, ctypes.byref(current_state),
                                                               0)
                    self.original_screensaver_state = bool(current_state.value)

                    if self.original_screensaver_state:
                        ctypes.windll.user32.SystemParametersInfoW(SPI_SETSCREENSAVEACTIVE, False, 0, 0)
                        self.log("已禁用屏幕保护程序")
                else:
                    self.log("提示: 非Windows系统，请手动设置电脑永不休眠并关闭屏幕保护")
            except Exception as e:
                self.log(f"警告: 修改电源/屏保设置失败，请手动设置 ({e})")

            # 启动防黑屏唤醒守护线程
            self.keep_alive_thread = threading.Thread(target=self.keep_alive_and_wake_loop, daemon=True)
            self.keep_alive_thread.start()
            self.log("已启动屏幕保活及唤醒守护服务")

            self.thread = threading.Thread(target=self.monitoring_loop, daemon=True)
            self.thread.start()

    def stop_monitoring(self):
        if self.is_running:
            self.is_running = False
            self.btn_start.config(state=tk.NORMAL)
            self.btn_stop.config(state=tk.DISABLED)
            self.log("=== 任务停止 ===")
            self.templates_cache.clear()

            try:
                if sys.platform == 'win32':
                    # 恢复执行状态
                    ES_CONTINUOUS = 0x80000000
                    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)

                    subprocess.run(['powercfg', '/change', 'monitor-timeout-ac', '10'], check=True, shell=True)
                    subprocess.run(['powercfg', '/change', 'standby-timeout-ac', '30'], check=True, shell=True)
                    self.log("已恢复系统休眠设置")

                    if self.original_screensaver_state is not None and self.original_screensaver_state:
                        SPI_SETSCREENSAVEACTIVE = 0x0011
                        ctypes.windll.user32.SystemParametersInfoW(SPI_SETSCREENSAVEACTIVE, True, 0, 0)
                        self.log("已恢复屏幕保护程序")
            except Exception as e:
                self.log(f"提示: 恢复电源/屏保设置失败，请手动检查 ({e})")
            self.update_status("状态: 已停止")


if __name__ == "__main__":
    pyautogui.PAUSE = 0.1
    pyautogui.FAILSAFE = True

    root = tk.Tk()
    app = VideoAutoClicker(root)
    root.mainloop()

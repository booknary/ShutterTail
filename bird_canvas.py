"""Zoomable oriented-image canvas with editable normalized boxes."""
import tkinter as tk
from PIL import Image, ImageTk
from bird_labels import target_sources


class BirdCanvas(tk.Canvas):
    def __init__(self, parent, changed, selected, deleted=None):
        super().__init__(parent, bg="#23282b", highlightthickness=0, cursor="crosshair")
        self.changed, self.selected_callback = changed, selected
        self.deleted_callback = deleted
        self.image = None
        self.targets = []
        self.selected_id = None
        self.scale, self.left, self.top = 1., 0., 0.
        self.mode = "选择 / 移动"
        self.gesture = None
        self.editable = True
        self.fit_on_resize = True
        self.bind("<Configure>", self.resized)
        self.bind("<MouseWheel>", self.zoom)
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.motion)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<ButtonPress-2>", lambda event: self.press(event, pan=True))
        self.bind("<B2-Motion>", self.motion)
        self.bind("<ButtonRelease-2>", self.release)
        self.bind("<Delete>", self.delete_selected)

    def delete_bounds(self, target):
        rect = self.screen(target["box"])
        if rect[2] < 0 or rect[0] > self.winfo_width() or rect[3] < 0 or rect[1] > self.winfo_height():
            return None
        x = max(0, min(self.winfo_width()-18, rect[2]-18))
        y = max(0, min(self.winfo_height()-18, rect[1]-24))
        return [x, y, x+18, y+18]

    def delete_selected(self, event=None):
        if self.editable and self.selected_id and self.deleted_callback:
            self.gesture = None
            self.deleted_callback(self.selected_id)
        return "break"

    def show_image(self, image):
        self.image = image
        self.selected_id = None
        self.fit_on_resize = True
        self.after_idle(self.fit)

    def resized(self,event=None):
        if self.image is not None and self.fit_on_resize:
            self.fit()
        else:
            self.redraw()

    def fit(self):
        if self.image is None:
            return
        self.fit_on_resize = True
        self.scale = min(max(1, self.winfo_width()-24)/self.image.width,
                         max(1, self.winfo_height()-24)/self.image.height)
        self.left = (self.winfo_width()-self.image.width*self.scale)/2
        self.top = (self.winfo_height()-self.image.height*self.scale)/2
        self.redraw()

    def point(self, x, y):
        return [max(0., min(1., (x-self.left)/self.scale/self.image.width)),
                max(0., min(1., (y-self.top)/self.scale/self.image.height))]

    def actual_size(self):
        if self.image is None:
            return
        self.fit_on_resize = False
        center_x, center_y = self.winfo_width()/2, self.winfo_height()/2
        image_x, image_y = (center_x-self.left)/self.scale, (center_y-self.top)/self.scale
        self.scale = 1.
        self.left, self.top = center_x-image_x, center_y-image_y
        self.redraw()

    def screen(self, box):
        return [self.left+box[0]*self.image.width*self.scale, self.top+box[1]*self.image.height*self.scale,
                self.left+box[2]*self.image.width*self.scale, self.top+box[3]*self.image.height*self.scale]

    def redraw(self):
        self.delete("all")
        if self.image is None:
            self.create_text(self.winfo_width()/2, self.winfo_height()/2, text="导入照片后在这里浏览和框选",
                             fill="#b7c9bd", font=("Microsoft YaHei UI", 12))
            return
        # Render only the viewport; zooming never allocates a giant full-size bitmap.
        cw, ch = max(1, self.winfo_width()), max(1, self.winfo_height())
        x1, y1 = max(0, -self.left/self.scale), max(0, -self.top/self.scale)
        x2, y2 = min(self.image.width, (cw-self.left)/self.scale), min(self.image.height, (ch-self.top)/self.scale)
        if x2 > x1 and y2 > y1:
            area = (int(x1), int(y1), min(self.image.width, int(x2)+1), min(self.image.height, int(y2)+1))
            pixels = self.image.crop(area)
            pixels = pixels.resize((max(1, round(pixels.width*self.scale)), max(1, round(pixels.height*self.scale))),
                                   Image.Resampling.BILINEAR)
            self.bitmap = ImageTk.PhotoImage(pixels)
            self.create_image(self.left+area[0]*self.scale, self.top+area[1]*self.scale,
                              image=self.bitmap, anchor="nw")
        for index, target in enumerate(self.targets):
            box = self.screen(target["box"])
            active = target["id"] == self.selected_id
            sources = target_sources(target)
            color = "#ffce74" if active else "#bda1fa" if "api" in sources else "#9dcfff" if "manual" in sources else "#76dfac"
            self.create_rectangle(*box, outline=color, width=3 if active else 2)
            name = f"{index+1}"+(" ✓" if target.get("manual") else "")
            self.create_text(box[0]+5, box[1]+5, text=name, fill=color, anchor="nw",
                             font=("Microsoft YaHei UI", 10, "bold"))
            if active:
                for x, y in ((box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3])):
                    self.create_rectangle(x-4, y-4, x+4, y+4, fill=color, outline="#172c24")
        if self.gesture and self.gesture["kind"] == "draw" and "end" in self.gesture:
            start, end = self.gesture["start"], self.gesture["end"]
            self.create_rectangle(*self.screen([min(start[0],end[0]), min(start[1],end[1]),
                                                 max(start[0],end[0]), max(start[1],end[1])]),
                                  outline="#ffce74", dash=(4, 3), width=2)
        if self.deleted_callback:
            for target in self.targets:
                bounds = self.delete_bounds(target)
                if bounds is not None:
                    self.create_rectangle(*bounds, fill="#a94d43" if self.editable else "#68766e", outline="")
                    self.create_text((bounds[0]+bounds[2])/2, (bounds[1]+bounds[3])/2, text="×",
                                     fill="white", font=("Microsoft YaHei UI", 12, "bold"))

    def zoom(self, event):
        if self.image is None:
            return
        self.fit_on_resize = False
        factor = 1.2 if event.delta > 0 else 1/1.2
        new = max(.02, min(6., self.scale*factor))
        factor = new/self.scale
        self.left = event.x-(event.x-self.left)*factor
        self.top = event.y-(event.y-self.top)*factor
        self.scale = new
        self.redraw()

    def press(self, event, pan=False):
        if self.image is None:
            return
        self.focus_set()
        if self.editable and not pan and self.mode != "平移" and getattr(self, "deleted_callback", None):
            for target in reversed(self.targets):
                bounds = self.delete_bounds(target)
                if bounds and bounds[0] <= event.x <= bounds[2] and bounds[1] <= event.y <= bounds[3]:
                    self.gesture = None
                    self.deleted_callback(target["id"])
                    return
        point = self.point(event.x, event.y)
        if pan or not self.editable or self.mode == "平移":
            self.gesture = dict(kind="pan", screen=(event.x,event.y), origin=(self.left,self.top))
        elif self.mode == "添加框":
            self.gesture = dict(kind="draw", start=point)
        else:
            for target in reversed(self.targets):
                rect = self.screen(target["box"])
                for corner, (x,y) in enumerate(((rect[0],rect[1]),(rect[2],rect[1]),
                                               (rect[0],rect[3]),(rect[2],rect[3]))):
                    if abs(event.x-x)<9 and abs(event.y-y)<9:
                        target = self.select(target["id"])
                        if target is None:
                            return
                        self.gesture = dict(kind="resize", target=target, start=point,
                                            original=target["box"][:], corner=corner)
                        return
                if rect[0]<=event.x<=rect[2] and rect[1]<=event.y<=rect[3]:
                    target = self.select(target["id"])
                    if target is None:
                        return
                    self.gesture = dict(kind="move", target=target, start=point, original=target["box"][:])
                    return
            self.select(None)
            self.gesture = dict(kind="pan", screen=(event.x,event.y), origin=(self.left,self.top))

    def select(self, identity):
        self.selected_id = identity
        self.selected_callback(identity)
        self.redraw()
        return next((target for target in self.targets if target["id"] == identity), None)

    def motion(self, event):
        if not self.gesture:
            return
        gesture = self.gesture
        point = self.point(event.x,event.y)
        if gesture["kind"] == "pan":
            self.fit_on_resize = False
            self.left = gesture["origin"][0]+event.x-gesture["screen"][0]
            self.top = gesture["origin"][1]+event.y-gesture["screen"][1]
        elif gesture["kind"] == "draw":
            gesture["end"] = point
        elif gesture["kind"] == "move":
            a,b,c,d = gesture["original"]
            dx = max(-a,min(1-c,point[0]-gesture["start"][0]))
            dy = max(-b,min(1-d,point[1]-gesture["start"][1]))
            gesture["target"]["box"] = [a+dx,b+dy,c+dx,d+dy]
        else:
            box = gesture["original"][:]
            corner = gesture["corner"]
            box[2 if corner%2 else 0] = point[0]
            box[3 if corner>=2 else 1] = point[1]
            gesture["target"]["box"] = [min(box[0],box[2]),min(box[1],box[3]),
                                         max(box[0],box[2]),max(box[1],box[3])]
        self.redraw()

    def release(self, event):
        gesture, self.gesture = self.gesture, None
        if not gesture:
            return
        if gesture["kind"] == "draw":
            start, end = gesture["start"], self.point(event.x,event.y)
            box = [min(start[0],end[0]),min(start[1],end[1]),max(start[0],end[0]),max(start[1],end[1])]
            if (box[2]-box[0])*self.image.width>=4 and (box[3]-box[1])*self.image.height>=4:
                self.changed(None, box)
        elif gesture["kind"] in {"move","resize"}:
            box = gesture["target"]["box"]
            if box[2]>box[0] and box[3]>box[1]:
                self.changed(gesture["target"]["id"], box)
            else:
                gesture["target"]["box"] = gesture["original"]
        self.redraw()

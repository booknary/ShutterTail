"""Bounded thumbnail cache, with decoding off the Tk event loop."""
from collections import OrderedDict
from queue import Empty, Queue
from threading import Thread
from PIL import ImageTk
from bird_images import load_image


class PhotoThumbnails:
    def __init__(self, owner, ready, size=(48, 40), limit=128):
        self.owner, self.ready, self.size, self.limit = owner, ready, size, limit
        self.cache = OrderedDict()
        self.errors = {}
        self.pending = set()
        self.results = Queue()
        self.generation = 0
        self.running = False
        self.closed = False
        self._poll = owner.after(80, self.poll)

    def get(self, identity):
        if identity in self.cache:
            self.cache.move_to_end(identity)
            return self.cache[identity]
        return None

    def request(self, groups):
        if self.closed or self.running:
            return
        batch = [g for g in groups if g['id'] not in self.cache and g['id'] not in self.pending]
        if not batch:
            return
        self.running = True
        generation = self.generation
        self.pending.update(g['id'] for g in batch)

        def worker():
            for group in batch:
                if self.closed or generation != self.generation:
                    break
                try:
                    pixels = load_image(group, thumbnail_size=self.size)
                    self.results.put((generation, group['id'], pixels, None))
                except Exception as exc:
                    self.results.put((generation, group['id'], None, str(exc)))
            self.results.put((generation, None, None, None))
        Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            while True:
                generation, identity, pixels, error = self.results.get_nowait()
                if identity is None:
                    self.running = False
                    self.ready(None, None)
                    continue
                if generation != self.generation:
                    continue
                self.pending.discard(identity)
                self.cache[identity] = ImageTk.PhotoImage(pixels, master=self.owner) if pixels is not None else None
                if error:
                    self.errors[identity] = error
                while len(self.cache) > self.limit:
                    removed,_ = self.cache.popitem(last=False)
                    self.errors.pop(removed,None)
                self.ready(identity, error)
        except Empty:
            pass
        if not self.closed:
            self._poll = self.owner.after(80, self.poll)

    def clear(self):
        self.generation += 1
        self.cache.clear()
        self.errors.clear()
        self.pending.clear()

    def close(self):
        self.closed = True
        self.generation += 1
        self.owner.after_cancel(self._poll)
        self.cache.clear()

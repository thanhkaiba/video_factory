"""vf-gpu: the only door into a rented GPU machine (Video Factory "GPU thuê").

The rented machine is not a worker: it runs ComfyUI (listening on 127.0.0.1 only) and this small server, keeps no
state that matters, and deletes itself when nobody has spoken to it for a while. Everything it makes is pulled back by
the app on the owner's own PC.
"""
__version__ = "1.0.0"

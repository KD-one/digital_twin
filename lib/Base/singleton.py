# class Singleton(object):
#     """ A python style singleton """
#     def __new__(cls, *args, **kw):
#         if not hasattr(cls, '_instance'):
#             org = super(Singleton, cls)
#             cls._instance = org.__new__(cls)
#         return cls._instance

class Singleton(type):
    """
    The Singleton class can be implemented in different ways in Python. Some
    possible methods include: base class, decorator, metaclass. We will use the
    metaclass because it is best suited for this purpose.
    """
    _instances = {}

    def __call__(cls, *args, **kwargs):
        """
        Possible changes to the value of the `__init__` argument do not affect
        the returned instance.
        """
        if cls not in cls._instances:
            instance = super().__call__(*args, **kwargs)
            cls._instances[cls] = instance
        return cls._instances[cls]
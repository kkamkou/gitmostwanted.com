from collections.abc import Sized, Iterator


class ResultBase:
    pass


class ResultWithRows(ResultBase, Iterator, Sized):
    def __init__(self, obj: dict):
        super().__init__()
        self.__iter = 0
        self.__rows = [x['f'] for x in obj.get('rows', [])] if int(obj['totalRows']) > 0 else []

    def __next__(self):
        if self.__iter >= len(self.__rows):
            raise StopIteration()
        v, self.__iter = list(map(lambda x: x['v'], self.__rows[self.__iter])), self.__iter + 1
        return v

    def __len__(self):
        return len(self.__rows)


class ResultJob(ResultWithRows):  # @todo #0:180m add field names from schema
    pass

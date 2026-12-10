from datetime import datetime


class SystemTools:

    @staticmethod
    def get_time():

        return datetime.now().strftime("%H:%M")
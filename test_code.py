try:
    (venv) C:\Projects\webdev\login\login>py main.py
    Traceback (most recent call last):
      File "C:\Projects\webdev\login\login\main.py", line 326, in <module>
        widget = window()
                 ^^^^^^^^
      File "C:\Projects\webdev\login\login\main.py", line 83, in __init__
        self.form.actioncheck.connect(lambda: self.on_action_triggered(self.form.actioncheck))
    TypeError: PySide6.QtCore.QObject.connect(): not enough arguments
    abhi_x = input('press enter to close')
except Exception as err:
    print(err)
    abhi_x = input('press enter to close')
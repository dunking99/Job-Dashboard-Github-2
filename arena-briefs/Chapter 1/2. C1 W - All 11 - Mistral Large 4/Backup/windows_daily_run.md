<!--
=====================================================================
PIECE 1.10  -  CHAPTER 1: FINDING
REQUIREMENT: How to run the refresh every day on Windows 11 (Task Scheduler + daily_refresh.bat).
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
=====================================================================
-->

# PIECE 1.10 - Run the refresh every day on Windows 11

**What this is:** plain instructions for making Windows run `refresh_all.py`
once a day, using `daily_refresh.bat` (the file next to this one).
**What it is not:** an app. There is nothing to install.

## 1. Before you start

1. Edit `daily_refresh.bat` and change this line to your real project folder:
   ```bat
   set "PROJECT_DIR=C:\Users\Alex\jobfinder"
   ```
   Tip: if your path has spaces, keep the quotes - they are already there.
2. Make sure `refresh_all.py` and the collector folders are inside that folder.
3. If you use a virtual environment named `venv`, the `.bat` activates it
   automatically (the `if exist "venv\Scripts\activate.bat"` line).

## 2. Create the scheduled task (one time only)

1. Press the **Windows key**, type `Task Scheduler`, and press **Enter**.
2. In the right-hand pane, click **Create Basic Task...**
3. **Name:** type `Daily job refresh`, click **Next**.
4. **Trigger:** choose **Daily**, click **Next**. Pick a start date and a time
   (for example 08:00), make sure **Recur every: 1 days** is set, click **Next**.
5. **Action:** choose **Start a program**, click **Next**.
6. **Program/script:** click **Browse** and select your `daily_refresh.bat` file.
7. **Add arguments (optional):** leave empty.
8. **Start in (optional):** type your project folder (the same path as
   `PROJECT_DIR`). This matters if your path has spaces.
9. Click **Next**, tick **Open the Properties dialog for this task when I
   click Finish**, then click **Finish**.
10. In the Properties window that opens:
    - On the **General** tab, tick **Run whether user is logged on or not**
      (this means the refresh also runs when you are not logged in; you will
      be asked for your Windows password once).
    - Tick **Run task as soon as possible after a scheduled start is missed**
      (so a missed run - e.g. the laptop was asleep - happens late instead of
      never).
    - Click **OK**.

## 3. Test it right now

1. In Task Scheduler, find **Daily job refresh** in the middle list.
2. Right-click it and choose **Run**.
3. Open `logs\daily_task.log` in your project folder. You should see the
   refresh output and, at the end, a line like:
   `09/02/2026 08:00:00 exit code 0`
   - `exit code 0` = everything ran (or was recorded) fine.
   - `exit code 1` = the runner itself had a problem - read the log above the line.

## 4. Where to look when something seems wrong

- `logs\daily_task.log` - one line per day with the exit code.
- `logs\refresh_YYYY-MM-DD_HHMM.log` - the full output of each step of each run.
- `run_history.sqlite` - table `run_history`: one row per step per run
  (`ok` / `failed` / `timeout` / `quota` / `skipped`).
- Piece 1.9's page (`streamlit run health_report_page.py`) shows which source
  looks unhealthy.

## 5. Turning it off

In Task Scheduler, right-click **Daily job refresh** and choose **Disable**
(or **Delete** to remove it completely).

## 6. Troubleshooting (beginner list)

- **"The task ran but nothing happened"** - open `logs\daily_task.log`. If it
  only has the date line, `python` was not found: use the full path to python
  in the `.bat`, e.g. `C:\Users\Alex\AppData\Local\Programs\Python\Python310\python.exe refresh_all.py`.
- **Exit code 0x1 (or 1)** - the runner crashed; read the log lines above it.
- **Path with spaces** - always keep the quotes around `%PROJECT_DIR%`, and
  fill in **Start in** in the task properties.
- **"Python not found"** - in the `.bat`, replace `python` with the full path
  to your `python.exe` (find it with `where python` in a Command Prompt).
- **The laptop was asleep at the scheduled time** - that is what
  "Run task as soon as possible after a scheduled start is missed" is for:
  Windows will run it as soon as the machine wakes. If the machine is fully
  off, the run simply does not happen - nothing breaks.

## 7. Remember: the computer must be on

Task Scheduler only runs while Windows is running. If the laptop is closed
and asleep, the daily run is skipped (or runs late if you enabled the
"missed start" option). A daily run also uses API quota - Reed allows about
1,000 calls a day and Jooble about 500 in total for the key - so keep the
default list in `refresh_all.py` light and use `--skip` for the heavy steps
on days you do not need them.

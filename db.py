"""SQLite 持久化层：成绩入库 + 趋势查询

用法：
  python3 db.py import data/fake_scores.csv     # 导入（重复导入会覆盖同场次）
  python3 db.py trend                            # 打印班级/科目趋势
  python3 db.py students                         # 学生名单
表结构：
  exams(id, name, date)
  students(sid, name, klass)
  scores(exam_id, sid, subject, score)   -- score 为 NULL 表示缺考
"""
import csv
import os
import sqlite3
import sys
from collections import defaultdict

import os as _os

_HERE = _os.path.dirname(_os.path.abspath(__file__))
DB = _os.environ.get("CLASSDASH_DB") or _os.path.join(_HERE, "data", "class.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS exams (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT UNIQUE NOT NULL,
  date TEXT
);
CREATE TABLE IF NOT EXISTS students (
  sid TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  klass TEXT
);
CREATE TABLE IF NOT EXISTS scores (
  exam_id INTEGER NOT NULL REFERENCES exams(id),
  sid TEXT NOT NULL REFERENCES students(sid),
  subject TEXT NOT NULL,
  score REAL,
  PRIMARY KEY (exam_id, sid, subject)
);
CREATE INDEX IF NOT EXISTS idx_scores_sid ON scores(sid);
CREATE INDEX IF NOT EXISTS idx_scores_subject ON scores(subject);
"""

META = {"学号", "姓名", "考试", "班级", "考号", "_满分"}


def connect():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    return con


def import_csv(path):
    from loader import load_many, load_rows, scan_dir
    if os.path.isdir(path):
        files = scan_dir(path)
        if not files:
            others = [f for f in os.listdir(path)
                      if f.lower().endswith((".xls", ".et", ".numbers"))]
            if others:
                raise SystemExit(
                    f"这个文件夹里只有 {others[0]} 这类旧格式，读不了。\n"
                    "请用 Excel 打开它 → 另存为「Excel 工作簿(*.xlsx)」→ 再放进来。"
                )
            raise SystemExit(
                f"这个文件夹里没有成绩文件：{path}\n"
                "支持 .xlsx / .xlsm / .csv；如果是 .xls（旧格式），请先用 Excel 另存为 .xlsx。"
            )
        rows = load_many(files)
        print(f"从目录读入 {len(files)} 个文件")
    else:
        rows = load_rows(path)
    if not rows:
        raise SystemExit("空文件")
    subjects = [c for c in rows[0].keys() if c not in META]
    # 每个场次、每科到底有没有有效分。没有的话不要给它插一堆 score=NULL 的行 ——
    # 插了会让「库里这场有哪些科目」跟着膨胀（混着分析两套科目名的表时尤其明显），
    # 导出后多出整列空白，报告端按科目取值就 KeyError。
    valid = {}
    for r in rows:
        en = r["考试"].strip()
        bucket = valid.setdefault(en, set())
        for s in subjects:
            v = (r.get(s) or "").strip()
            if v not in ("", "缺", "缺考", "-", "—"):
                bucket.add(s)
    con = connect()
    cur = con.cursor()
    exams = {}
    n = 0
    for r in rows:
        en = r["考试"].strip()
        if en not in exams:
            cur.execute("INSERT OR IGNORE INTO exams(name) VALUES (?)", (en,))
            cur.execute("SELECT id FROM exams WHERE name=?", (en,))
            exams[en] = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO students(sid,name,klass) VALUES (?,?,?) "
            "ON CONFLICT(sid) DO UPDATE SET name=excluded.name, klass=COALESCE(excluded.klass, students.klass)",
            (r["学号"].strip(), r["姓名"].strip(), (r.get("班级") or "").strip()))
        for s in subjects:
            if s not in valid.get(en, ()):
                continue            # 这一科在这一场一个分都没有，不建行
            v = (r.get(s) or "").strip()
            score = None if v in ("", "缺", "缺考", "-", "—") else float(v)
            cur.execute(
                "INSERT INTO scores(exam_id,sid,subject,score) VALUES (?,?,?,?) "
                "ON CONFLICT(exam_id,sid,subject) DO UPDATE SET score=excluded.score",
                (exams[en], r["学号"].strip(), s, score))
            n += 1
    con.commit()
    print(f"导入 {len(rows)} 行 / {len(exams)} 场考试 / {n} 条分数 -> {DB}")
    con.close()


def exam_trend():
    con = connect()
    cur = con.cursor()
    cur.execute("SELECT id, name FROM exams ORDER BY id")
    exams = cur.fetchall()
    out = []
    for eid, name in exams:
        cur.execute("SELECT subject, AVG(score), COUNT(score) FROM scores "
                    "WHERE exam_id=? AND score IS NOT NULL GROUP BY subject", (eid,))
        subj = {s: {"avg": round(a, 1), "n": c} for s, a, c in cur.fetchall()}
        cur.execute("SELECT sid, SUM(score) FROM scores WHERE exam_id=? AND score IS NOT NULL "
                    "GROUP BY sid", (eid,))
        totals = [t for _, t in cur.fetchall()]
        out.append({
            "考试": name,
            "科目": subj,
            "总分平均": round(sum(totals) / len(totals), 1) if totals else 0,
            "人数": len(totals),
        })
    con.close()
    return out


def student_rank_history(sid):
    con = connect()
    cur = con.cursor()
    cur.execute("SELECT id, name FROM exams ORDER BY id")
    hist = []
    for eid, name in cur.fetchall():
        cur.execute("SELECT sid, SUM(score) t FROM scores WHERE exam_id=? AND score IS NOT NULL "
                    "GROUP BY sid ORDER BY t DESC", (eid,))
        ranked = cur.fetchall()
        rank = next((i + 1 for i, (s, _) in enumerate(ranked) if s == sid), None)
        total = dict(ranked).get(sid)
        hist.append({"考试": name, "名次": rank, "总分": total, "人数": len(ranked)})
    con.close()
    return hist


def list_exams_detail():
    """每场考试一条：名字 / 人数 / 科目数 / 分数条数 / 缺考条数。

    给「往期成绩」列表用：老师要知道库里现在有哪些场、各多少数据，才好决定
    拿哪几场来比、以及删掉哪些不该留的。
    """
    con = connect()
    cur = con.cursor()
    cur.execute("SELECT id, name FROM exams ORDER BY id")
    rows = cur.fetchall()
    out = []
    for eid, name in rows:
        cur.execute(
            "SELECT COUNT(DISTINCT sid), COUNT(DISTINCT subject), "
            "       SUM(CASE WHEN score IS NOT NULL THEN 1 ELSE 0 END), "
            "       SUM(CASE WHEN score IS NULL THEN 1 ELSE 0 END) "
            "FROM scores WHERE exam_id=?", (eid,))
        people, subjects, filled, blank = cur.fetchone()
        out.append({
            "考试": name,
            "人数": people or 0,
            "科目数": subjects or 0,
            "分数条数": filled or 0,
            "缺考条数": blank or 0,
        })
    con.close()
    return out


def delete_exam(name):
    """删掉一场考试的全部分数与考次记录，返回删掉的分数条数（0 = 库里没这场）。

    只删这一场：``students`` 里的学生档案保留，因为同名同学很可能还考过别的场次；
    ``scores`` 按 exam_id 整批删，``exams`` 里那条也删掉，让「往期」列表同步消失。
    """
    key = (name or "").strip()
    if not key:
        return 0
    con = connect()
    cur = con.cursor()
    cur.execute("SELECT id FROM exams WHERE name=?", (key,))
    row = cur.fetchone()
    if not row:
        con.close()
        return 0
    eid = row[0]
    cur.execute("DELETE FROM scores WHERE exam_id=?", (eid,))
    n = cur.rowcount or 0
    cur.execute("DELETE FROM exams WHERE id=?", (eid,))
    con.commit()
    con.close()
    return n


def class_stats():
    """班级基本情况：有多少人、考过几场、涉及几科（首页班级卡片用）。"""
    out = {"students": 0, "exams": 0, "subjects": 0}
    try:
        con = connect()
        cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM students")
        out["students"] = (cur.fetchone() or [0])[0]
        cur.execute("SELECT COUNT(*) FROM exams")
        out["exams"] = (cur.fetchone() or [0])[0]
        cur.execute("SELECT COUNT(DISTINCT subject) FROM scores")
        out["subjects"] = (cur.fetchone() or [0])[0]
        con.close()
    except Exception:  # noqa: BLE001  库还没建好就当空班
        pass
    return out


def rename_exam(old, new):
    """给一场考试改名，返回 (改了几场, 出错说明)。

    老师常见诉求：两份表都叫「周考」，入库后想分清「周考（10.18）」「周考（11.2）」；
    或者第一次起了个潦草的名字想改顺。分数行靠 exam_id 关联，改 name 就够。
    """
    o = (old or "").strip()
    n = (new or "").strip()
    if not o or not n:
        return 0, "名字不能空着"
    if o == n:
        return 0, "新名字和原来一样"
    con = connect()
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM exams WHERE name=?", (n,))
    if (cur.fetchone() or [0])[0]:
        con.close()
        return 0, f"库里已经有一场叫「{n}」了，换个名字"
    cur.execute("UPDATE exams SET name=? WHERE name=?", (n, o))
    cnt = cur.rowcount or 0
    con.commit()
    con.close()
    return cnt, ("" if cnt else f"库里没有「{o}」这场")


def reset():
    """清库：换班/换学期、或测试数据污染时用"""
    con = connect()
    con.executescript("DELETE FROM scores; DELETE FROM exams; DELETE FROM students;")
    con.commit()
    con.close()
    print("已清空数据库（scores / exams / students）")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "trend"
    if cmd == "import":
        import_csv(sys.argv[2] if len(sys.argv) > 2 else "data/fake_scores.csv")
    elif cmd == "trend":
        for e in exam_trend():
            print(f"{e['考试']}: 总分平均 {e['总分平均']} | 人数 {e['人数']} | "
                  + " ".join(f"{s}{v['avg']}" for s, v in e["科目"].items()))
    elif cmd == "exams":
        for e in list_exams_detail():
            print(f"{e['考试']}: {e['人数']} 人 / {e['科目数']} 科 / "
                  f"{e['分数条数']} 条分数 / {e['缺考条数']} 条缺考")
    elif cmd == "delete":
        if len(sys.argv) < 3:
            raise SystemExit("用法：python db.py delete 考试名")
        got = delete_exam(sys.argv[2])
        print(f"已删除「{sys.argv[2]}」的 {got} 条分数" if got else f"库里没有「{sys.argv[2]}」")
    elif cmd == "reset":
        reset()
    elif cmd == "students":
        con = connect()
        for r in con.execute("SELECT sid,name,klass FROM students ORDER BY sid"):
            print(*r)
        con.close()
    else:
        print(__doc__)

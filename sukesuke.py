#!/usr/bin/env python3
import argparse
import os
import sqlite3
import sys
from datetime import datetime

# データベースファイルのパス（実行スクリプトと同じディレクトリ）
DB_NAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sukesuke.db")


def init_db():
    """データベースとテーブルを初期化、および既存DBへのカラム追加を行う"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # tasksテーブルの作成（新規作成用）
    # is_completed: 0 = 未完了, 1 = 完了
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            title TEXT NOT NULL,
            due_date TEXT,
            is_completed INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """
    )

    # 【既存データへの配慮】is_completed カラムが存在しない古いDBがある場合、自動でカラムを追加する
    cursor.execute("PRAGMA table_info(tasks)")
    columns = [column[1] for column in cursor.fetchall()]

    if "is_completed" not in columns:
        try:
            cursor.execute(
                "ALTER TABLE tasks ADD COLUMN is_completed INTEGER DEFAULT 0"
            )
            conn.commit()
        except sqlite3.OperationalError as e:
            print(
                f"Warning: データベースのアップデート中にエラーが発生しました: {e}",
                file=sys.stderr,
            )

    conn.commit()
    conn.close()


def add_task(task_type, title, due_date):
    """新しいタスクを追加する"""
    # バリデーション: 就活タスクの場合は締切日(due)を必須とする
    if task_type == "job_hunting" and not due_date:
        print(
            "Error: 就活タスク('job_hunting')には締切日(--due)が必須です。",
            file=sys.stderr,
        )
        sys.exit(1)

    # 日付フォーマットの簡易チェック (YYYY-MM-DD)
    if due_date:
        try:
            datetime.strptime(due_date, "%Y-%m-%d")
        except ValueError:
            print(
                "Error: 締切日のフォーマットは 'YYYY-MM-DD' で指定してください。",
                file=sys.stderr,
            )
            sys.exit(1)

    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO tasks (type, title, due_date, is_completed, created_at)
        VALUES (?, ?, ?, 0, ?)
    """,
        (task_type, title, due_date, created_at),
    )
    conn.commit()
    conn.close()

    print(f"Success: タスク『{title}』を追加しました。")


def complete_task(task_id):
    """指定されたIDのタスクを完了状態にする"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # 指定されたIDのタスクが存在するか確認
    cursor.execute("SELECT title, is_completed FROM tasks WHERE id = ?", (task_id,))
    task = cursor.fetchone()

    if not task:
        print(
            f"Error: ID {task_id} のタスクは見つかりませんでした。",
            file=sys.stderr,
        )
        conn.close()
        sys.exit(1)

    if task[1] == 1:
        print(f"Info: タスク『{task[0]}』は既に完了しています。")
        conn.close()
        return

    # ステータスを完了（1）に更新
    cursor.execute(
        "UPDATE tasks SET is_completed = 1 WHERE id = ?", (task_id,)
    )
    conn.commit()
    conn.close()

    print(f"Success: ID {task_id} 『{task[0]}』を完了にしました！")


def list_tasks():
    """タスクを就活と院試に分類し、未完了・完了が判別できるように綺麗に表示する"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # 就活タスクの取得（未完了を優先 -> 締切が近い順）
    cursor.execute(
        """
        SELECT id, title, due_date, is_completed 
        FROM tasks 
        WHERE type = 'job_hunting' 
        ORDER BY is_completed ASC, due_date ASC
    """
    )
    job_tasks = cursor.fetchall()

    # 院試タスクの取得（未完了を優先 -> 追加された順）
    cursor.execute(
        """
        SELECT id, title, is_completed 
        FROM tasks 
        WHERE type = 'exam_study' 
        ORDER BY is_completed ASC, id ASC
    """
    )
    exam_tasks = cursor.fetchall()

    conn.close()

    # 状態を視認しやすくするための記号定義
    # ターミナル環境を選ばない標準的な表記（[ ] = 未完了, [✔] = 完了）
    def get_status_marker(is_completed):
        return "[✔] 完了" if is_completed == 1 else "[ ] 未完了"

    # --- 画面出力 ---
    print("=" * 65)
    print(" 💼 就活タスク (Job Hunting) - 締切管理")
    print("=" * 65)
    if not job_tasks:
        print("  該当するタスクはありません。")
    else:
        print(f"  {'ID':<8} | {'ステータス':<8} | {'締切日':<10} | {'タスク名'}")
        print("  " + "-" * 59)
        for row in job_tasks:
            status = get_status_marker(row[3])
            print(f"  [ID: {row[0]:<2}] | {status:<6} | {row[2]:<10} | {row[1]}")

    print("\n" + "=" * 65)
    print(" ✏️ 院試勉強タスク (Exam Study) - 日々の進捗ベース")
    print("=" * 65)
    if not exam_tasks:
        print("  該当するタスクはありません。")
    else:
        print(f"  {'ID':<8} | {'ステータス':<8} | {'タスク名'}")
        print("  " + "-" * 59)
        for row in exam_tasks:
            status = get_status_marker(row[2])
            print(f"  [ID: {row[0]:<2}] | {status:<6} | {row[1]}")
    print("=" * 65)


def main():
    init_db()

    parser = argparse.ArgumentParser(
        description="スケ助: 就活＆院試並行管理CLIツール (ステータス管理機能付き)"
    )
    subparsers = parser.add_subparsers(dest="command", help="実行するコマンド")

    # add コマンドの定義
    parser_add = subparsers.add_parser("add", help="タスクを追加します")
    parser_add.add_argument(
        "--type",
        choices=["job_hunting", "exam_study"],
        required=True,
        help="タスクの種類 (job_hunting: 就活 / exam_study: 院試)",
    )
    parser_add.add_argument(
        "--title", required=True, help="タスクのタイトル"
    )
    parser_add.add_argument(
        "--due",
        help="締切日 (YYYY-MM-DD) ※job_huntingの場合は必須",
        default=None,
    )

    # done コマンドの定義
    parser_done = subparsers.add_parser(
        "done", help="指定したIDのタスクを完了にします"
    )
    parser_done.add_argument(
        "--id", type=int, required=True, help="完了にするタスクのID"
    )

    # list コマンドの定義
    subparsers.add_parser("list", help="タスク一覧を綺麗に表示します")

    args = parser.parse_args()

    # コマンドの振り分け
    if args.command == "add":
        add_task(args.type, args.title, args.due)
    elif args.command == "done":
        complete_task(args.id)
    elif args.command == "list":
        list_tasks()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
import os
import sqlite3
from datetime import datetime
import streamlit as str_tpl

# 最新の Google GenAI ライブラリを使用
try:
    from google import genai
except ImportError:
    genai = None

# ページ基本設定
str_tpl.set_page_config(
    page_title="スケ助 - 就活＆院試並行管理アプリ",
    page_icon="📅",
    layout="centered",
    initial_sidebar_state="expanded",
)

# データベースファイルのパス
DB_NAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sukesuke.db")


def init_db():
    """データベースとテーブルを初期化、および既存DBへのカラム追加を行う"""
    # Gitクローン直後など、DBが存在しない環境への安全性補強
    os.makedirs(os.path.dirname(DB_NAME), exist_ok=True)
    
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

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

    # マイグレーション対応
    cursor.execute("PRAGMA table_info(tasks)")
    columns = [column[1] for column in cursor.fetchall()]

    if "is_completed" not in columns:
        try:
            cursor.execute(
                "ALTER TABLE tasks ADD COLUMN is_completed INTEGER DEFAULT 0"
            )
            conn.commit()
        except sqlite3.OperationalError:
            pass

    conn.commit()
    conn.close()


def add_task(task_type, title, due_date):
    """新しいタスクを追加する"""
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


def complete_task(task_id):
    """指定されたIDのタスクを完了状態にする"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE tasks SET is_completed = 1 WHERE id = ?", (task_id,)
    )
    conn.commit()
    conn.close()


def get_tasks(task_type, only_incomplete=False):
    """指定した種類のタスク一覧を取得する"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    condition = "WHERE type = ?"
    if only_incomplete:
        condition += " AND is_completed = 0"

    if task_type == "job_hunting":
        query = f"SELECT id, title, due_date, is_completed FROM tasks {condition} ORDER BY is_completed ASC, due_date ASC"
    else:
        query = f"SELECT id, title, is_completed FROM tasks {condition} ORDER BY is_completed ASC, id ASC"

    cursor.execute(query, (task_type,))
    tasks = cursor.fetchall()
    conn.close()
    return tasks


def generate_ai_advice(api_key, model_name, job_tasks, exam_tasks):
    """Gemini API を呼び出して未完了タスクに基づくスケジュールアドバイスを生成する"""
    if not genai:
        raise ImportError("`google-genai` パッケージがインストールされていません。")

    # 最新の Client 構造で初期化
    client = genai.Client(api_key=api_key)

    # AIに渡すデータの構造化テキストを作成
    job_context = ""
    if job_tasks:
        for _, title, due_date, _ in job_tasks:
            job_context += f"- {title} (締切日: {due_date})\n"
    else:
        job_context = "なし\n"

    exam_context = ""
    if exam_tasks:
        for _, title, _ in exam_tasks:
            exam_context += f"- {title}\n"
    else:
        exam_context = "なし\n"

    # 動的に現在の日付を取得してプロンプトの精度を上げる
    current_date = datetime.now().strftime("%Y年%m月%d日（%A）")

    prompt = f"""
あなたは就活と院試の勉強の並行処理に悩む学生を支える敏腕スケジュール管理アドバイザー「スケ助」です。
現在の日時を「{current_date}」として、以下の残っている未完了タスクのデータを分析してください。

【現在の未完了・就活タスク（デッドライン駆動型）】
{job_context}
【現在の未完了・院試勉強タスク（プログレス駆動型）】
{exam_context}

■ アドバイス要求事項：
1. 就活のデッドライン（締め切り日）を絶対に厳守すること。
2. 院試勉強のノルマを、今週の残りの曜日でどのように時間配分・リスケジュールして進めるべきか、具体的かつ現実的な日々の計画案を提案してください。
3. 焦っている学生に寄り添う、親身かつ的確な励ましの言葉も添えてください。

Markdown形式で読みやすく出力してください。
"""

    # 選択されたモデルを動的に使用して生成
    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
    )
    return response.text


# --- アプリケーション実行部 ---
def main():
    init_db()

    str_tpl.title("📅 スケ助")
    str_tpl.caption(
        "就活＆院試の並行タスク管理 ＋ GeminiによるAIリスケアドバイス"
    )

    # -----------------------------------------------------------------
    # ■ サイドバー: 設定パネル (APIキー ＆ モデル選択)
    # -----------------------------------------------------------------
    str_tpl.sidebar.header("🔑 API設定")
    
    api_key = ""
    
    # 1. 優先: Streamlit Secretsからの自動読み込み
    try:
        if "GEMINI_API_KEY" in str_tpl.secrets:
            api_key = str_tpl.secrets["GEMINI_API_KEY"]
            str_tpl.sidebar.success("✅ APIキーは安全に読み込み済みです")
    except FileNotFoundError:
        # secrets.tomlが存在しない場合は無視してフォールバックへ
        pass

    # 2. フォールバック: Secretsにない場合は入力フォームを表示
    if not api_key:
        env_key = os.environ.get("GEMINI_API_KEY", "")
        api_key = str_tpl.sidebar.text_input(
            "Gemini API Key",
            value=env_key,
            type="password",
            placeholder="AI機能を使うには入力してください",
            help="`.streamlit/secrets.toml` に設定すると次回から自動入力されます。"
        )

    # Git環境＆QA最新報告対応: 確実に動く実在のモデルのみに限定
    str_tpl.sidebar.markdown("---")
    str_tpl.sidebar.header("🧠 AIモデル選択")
    model_choice = str_tpl.sidebar.selectbox(
        "相談するモデルを選んでください",
        options=[
            "gemini-2.5-flash",  # 最新かつ無料枠が広い大本命
            "gemini-2.0-flash"   # 予備の安定モデル
        ],
        index=0,
        help="無料枠の制限(limit: 0)を避けるため、確実に稼働するFlashモデルに絞っています。"
    )

    if not api_key:
        str_tpl.sidebar.warning(
            "⚠️ APIキーが設定されていません。入力（またはSecretsに設定）すると「🤖 AIスケジュール相談」タブが解放されます。"
        )

    # -----------------------------------------------------------------
    # ■ メイン画面: タブによる画面の分離
    # -----------------------------------------------------------------
    tab_titles = ["💼 就活タスク (Job)", "✏️ 院試勉強タスク (Exam)"]
    if api_key:
        tab_titles.append("🤖 AIスケジュール相談")

    tabs = str_tpl.tabs(tab_titles)

    # -----------------------------------------------------------------
    # 1. 💼 就活タスク タブ
    # -----------------------------------------------------------------
    with tabs[0]:
        str_tpl.subheader("就活タスクの追加")
        with str_tpl.form(key="job_add_form", clear_on_submit=True):
            job_title = str_tpl.text_input(
                "タスク名 (必須)", placeholder="A社 エントリーシート提出"
            )
            job_due = str_tpl.date_input("締切日 (必須)")
            submit_job = str_tpl.form_submit_button(label="就活タスクを追加")

            if submit_job:
                if not job_title.strip():
                    str_tpl.error("タスク名を入力してください。")
                else:
                    due_str = job_due.strftime("%Y-%m-%d")
                    add_task("job_hunting", job_title.strip(), due_str)
                    str_tpl.success(f"追加しました: {job_title}")
                    str_tpl.rerun()

        str_tpl.markdown("---")
        str_tpl.subheader("就活タスク一覧")

        job_tasks = get_tasks("job_hunting")
        if not job_tasks:
            str_tpl.info("現在、該当する就活タスクはありません。")
        else:
            for task_id, title, due_date, is_completed in job_tasks:
                with str_tpl.container(border=True):
                    col_status, col_content, col_btn = str_tpl.columns(
                        [1.5, 5, 2]
                    )
                    if is_completed == 1:
                        col_status.markdown("### 🟢 `完了` ")
                        col_content.markdown(
                            f"~~{title}~~\n\n<small style='color: gray;'>締切: {due_date}</small>",
                            unsafe_allow_html=True,
                        )
                    else:
                        col_status.markdown("### 🟡 `未完` ")
                        col_content.markdown(
                            f"**{title}**\n\n📅 **締切: {due_date}**"
                        )
                        if col_btn.button(
                            "完了にする", key=f"btn_job_{task_id}", type="primary"
                        ):
                            complete_task(task_id)
                            str_tpl.rerun()

    # -----------------------------------------------------------------
    # 2. ✏️ 院試勉強タスク タブ
    # -----------------------------------------------------------------
    with tabs[1]:
        str_tpl.subheader("院試勉強タスクの追加")
        with str_tpl.form(key="exam_add_form", clear_on_submit=True):
            exam_title = str_tpl.text_input(
                "タスク名 (必須)", placeholder="線形代数学 過去問2024の解き直し"
            )
            submit_exam = str_tpl.form_submit_button(label="院試タスクを追加")

            if submit_exam:
                if not exam_title.strip():
                    str_tpl.error("タスク名を入力してください。")
                else:
                    add_task("exam_study", exam_title.strip(), None)
                    str_tpl.success(f"追加しました: {exam_title}")
                    str_tpl.rerun()

        str_tpl.markdown("---")
        str_tpl.subheader("院試勉強タスク一覧")

        exam_tasks = get_tasks("exam_study")
        if not exam_tasks:
            str_tpl.info("現在、該当する院試タスクはありません。")
        else:
            for task_id, title, is_completed in exam_tasks:
                with str_tpl.container(border=True):
                    col_status, col_content, col_btn = str_tpl.columns(
                        [1.5, 5, 2]
                    )
                    if is_completed == 1:
                        col_status.markdown("### 🟢 `完了` ")
                        col_content.markdown(f"~~{title}~~")
                    else:
                        col_status.markdown("### 🟡 `未完` ")
                        col_content.markdown(f"**{title}**")
                        if col_btn.button(
                            "完了にする", key=f"btn_exam_{task_id}", type="primary"
                        ):
                            complete_task(task_id)
                            str_tpl.rerun()

    # -----------------------------------------------------------------
    # 3. 🤖 AIスケジュール相談 タブ 
    # -----------------------------------------------------------------
    if api_key:
        with tabs[2]:
            str_tpl.subheader(f"🤖 スケ助のAIリスケ相談 ({model_choice})")
            str_tpl.write(
                "現在のあなたのデータベースから未完了のタスク情報を抽出し、Geminiが両立のための時間配分を提案します。"
            )

            if str_tpl.button(
                "現在の進捗を分析してアドバイスをもらう",
                type="primary",
                use_container_width=True,
            ):
                incomplete_job = get_tasks("job_hunting", only_incomplete=True)
                incomplete_exam = get_tasks("exam_study", only_incomplete=True)

                if not incomplete_job and not incomplete_exam:
                    str_tpl.success(
                        "🎉 現在、未完了のタスクはありません！素晴らしい進捗です。"
                    )
                else:
                    try:
                        with str_tpl.spinner(f"スケ助がタスクを分析してアドバイスを生成中..."):
                            advice_text = generate_ai_advice(
                                api_key, model_choice, incomplete_job, incomplete_exam
                            )

                        str_tpl.markdown("---")
                        str_tpl.markdown("### 📋 スケ助からのアドバイス・提案")
                        str_tpl.info(advice_text)

                    except Exception as e:
                        error_msg = str(e)
                        if "503" in error_msg or "UNAVAILABLE" in error_msg:
                            str_tpl.error(
                                "⚠️ **現在サーバーが混雑しています（503 UNAVAILABLE）。**\n\n"
                                "サイドバーの「🧠 AIモデル選択」から別のモデルに切り替えて、再度お試しください。"
                            )
                        elif "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg:
                            str_tpl.error(
                                "⚠️ **無料枠の制限に達しました（429 RESOURCE_EXHAUSTED）。**\n\n"
                                "現在選択しているモデルの制限が厳しい可能性があります。サイドバーから制限の緩いモデルに切り替えて、再度お試しください。"
                            )
                        else:
                            str_tpl.error(
                                f"⚠️ **予期せぬエラーが発生しました。**\n\nAPIキーが正しいか、またはモデルを変更して再度お試しください。\n\n詳細: `{error_msg}`"
                            )


if __name__ == "__main__":
    main()
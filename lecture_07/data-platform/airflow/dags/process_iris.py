from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime, timedelta
import subprocess
import smtplib
from email.mime.text import MIMEText
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score
import pendulum

# ----------------------
# DAG Configuration
# ----------------------
kyiv_tz = pendulum.timezone("Europe/Kiev")

default_args = {
    'owner': 'me',
    'depends_on_past': False,
    'retries': 1,
    'retry_delay': timedelta(minutes=5),
}

dag = DAG(
    dag_id='process_iris',
    default_args=default_args,
    description='Process Iris dataset, train ML model and send email',
    start_date=datetime(2025, 4, 22, tzinfo=kyiv_tz),
    end_date=datetime(2025, 4, 24, tzinfo=kyiv_tz),
    schedule_interval='0 1 * * *', 
    max_active_runs=1,
    catchup=True  
)

# ----------------------
# Task 1: dbt transformation
# ----------------------
def run_dbt(ds, **kwargs):

    print(f"Processing date: {ds}")
    
    result = subprocess.run(
        [
            "dbt", "run",
            "--project-dir", "/opt/airflow/dags/dbt/homework",
            "--vars", f"process_date: '{ds}'"
        ],
        capture_output=True,
        text=True
    )
    print(result.stdout)
    print(result.stderr)
    
    if "Completed successfully" not in result.stdout:
        raise Exception("DBT job failed. Task will be marked as FAILED.")

dbt_task = PythonOperator(
    task_id='dbt_transform',
    python_callable=run_dbt,
    provide_context=True,
    dag=dag
)

# ----------------------
# Task 2: ML learning
# ----------------------
def train_model(ds, **kwargs):

    processed_file = f"/opt/airflow/dags/dbt/homework/target/iris_processed_{ds}.csv"
    
    try:
        df = pd.read_csv(processed_file)
    except FileNotFoundError:
        raise Exception(f"Processed dataset for {ds} not found. Make sure dbt ran successfully.")

    X = df.drop("species", axis=1)
    y = df["species"]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    model = RandomForestClassifier()
    model.fit(X_train, y_train)
    preds = model.predict(X_test)
    acc = accuracy_score(y_test, preds)
    print(f"Model Accuracy for {ds}: {acc}")

    if acc < 0.7:
        raise Exception(f"Model accuracy too low for {ds}!")

ml_task = PythonOperator(
    task_id='train_model',
    python_callable=train_model,
    provide_context=True,
    dag=dag
)

# ----------------------
# Task 3: Email notification
# ----------------------
def send_email(ds, **kwargs):
    sender = "yuliasachkova@gmail.com"
    receiver = "yuliasachkova@gmail.com"
    msg = MIMEText(f"Pipeline process_iris finished successfully for {ds}!")
    msg['Subject'] = f"Airflow Notification - {ds}"
    msg['From'] = sender
    msg['To'] = receiver

    try:
        with smtplib.SMTP("localhost") as server:
            server.send_message(msg)
        print(f"Email sent successfully for {ds}!")
    except Exception as e:
        print(f"Email sending failed for {ds}: {e}")
        raise

email_task = PythonOperator(
    task_id='send_email',
    python_callable=send_email,
    provide_context=True,
    dag=dag
)

# ----------------------
# Task chaining
# ----------------------
dbt_task >> ml_task >> email_task
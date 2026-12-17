from databricks.sdk import WorkspaceClient


HOST = "https://dbc-97261c5f-9029.cloud.databricks.com"
WAREHOUSE_ID = "b8f3c2c4e970e93b"


workspace = WorkspaceClient(
    host=HOST,
    auth_type="external-browser",
)

resultado = workspace.statement_execution.execute_statement(
    warehouse_id=WAREHOUSE_ID,
    statement="SELECT 1 AS teste",
    wait_timeout="30s",
)

print("Status:", resultado.status.state)
print("Resultado:", resultado.result.data_array if resultado.result else None)

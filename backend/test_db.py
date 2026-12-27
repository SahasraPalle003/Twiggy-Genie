from app.db import test_connection

result = test_connection()

print("Database connection successful:", result)
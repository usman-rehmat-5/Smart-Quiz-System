from flask import g
import flask_mysqldb
from flask_mysqldb import MySQL

# Compatibility fix: Flask-MySQLdb can return None on Flask 2.x if ctx is captured too early.
# Using flask.g keeps the connection bound to the active request/app context.
flask_mysqldb.ctx = g

# Initialize MySQL instance
mysql = MySQL()

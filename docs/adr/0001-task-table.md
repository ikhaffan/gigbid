# 0001: The tasks table is the queue
An approval and its resume task must commit together, which Redis cannot do with the database. Arq only triggers the worker loop.

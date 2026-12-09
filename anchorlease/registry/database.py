from contextlib import contextmanager
import json
import sqlite3

SCHEMA = '''
CREATE TABLE IF NOT EXISTS encoders (index_id TEXT, version TEXT, doc TEXT NOT NULL,
    PRIMARY KEY(index_id, version));
CREATE TABLE IF NOT EXISTS assessments (index_id TEXT, key TEXT, report TEXT NOT NULL,
    PRIMARY KEY(index_id, key));
CREATE TABLE IF NOT EXISTS live_index (index_id TEXT PRIMARY KEY, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cache_pages (index_id TEXT, plan TEXT, anchor TEXT, doc TEXT NOT NULL,
    PRIMARY KEY(index_id, plan, anchor), FOREIGN KEY(index_id, plan) REFERENCES assessments(index_id, key));
CREATE TABLE IF NOT EXISTS publications (index_id TEXT, plan TEXT, doc TEXT NOT NULL, PRIMARY KEY(index_id, plan));
'''


@contextmanager
def database(path):
    link = sqlite3.connect(path, isolation_level=None, timeout=4)
    try:
        link.execute('PRAGMA foreign_keys=ON')
        link.execute('PRAGMA journal_mode=WAL')
        link.executescript(SCHEMA)
        link.execute('BEGIN IMMEDIATE')
        try:
            yield link
        except BaseException:
            link.rollback()
            raise
        else:
            link.commit()
    finally:
        link.close()


def select(link, query, params, default=None):
    data = link.execute(query, params).fetchone()
    return json.loads(data[0]) if data else default

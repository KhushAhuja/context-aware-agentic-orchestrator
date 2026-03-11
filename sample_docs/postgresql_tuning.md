# PostgreSQL Performance Tuning Guide

PostgreSQL is a powerful, open-source relational database system with a focus on extensibility and standards compliance. This guide covers essential performance tuning strategies for production deployments.

## Memory Configuration

### shared_buffers

The shared_buffers parameter determines how much memory PostgreSQL uses for caching data. The recommended starting point is 25% of the system's total RAM, but should not exceed 40%. For a server with 64GB RAM, setting shared_buffers to 16GB is a reasonable starting point.

When shared_buffers is too small, PostgreSQL relies heavily on the operating system's page cache, resulting in double caching overhead. When it is too large, it can cause issues with the operating system's own memory management.

### effective_cache_size

This parameter tells the PostgreSQL query planner how much memory is available for caching data. It does not allocate memory but helps the planner choose the most efficient query plans. Set this to approximately 75% of total system memory. For a 64GB system, 48GB is appropriate.

### work_mem

work_mem controls the amount of memory used for internal sort operations and hash tables before writing to temporary disk files. The default value of 4MB is often too low for complex queries. Each sort or hash operation in a query can use up to this amount, so be cautious with high values as multiple operations can occur simultaneously.

A general formula: work_mem = (Total RAM - shared_buffers) / (max_connections * 3). For complex analytical workloads, higher values (64MB-256MB) may be appropriate, while OLTP workloads typically need less (8MB-32MB).

### maintenance_work_mem

This parameter sets the maximum amount of memory to be used by maintenance operations such as VACUUM, CREATE INDEX, and ALTER TABLE ADD FOREIGN KEY. Setting this value higher than work_mem can lead to improved performance for maintenance operations. A typical recommendation is 1GB for systems with sufficient RAM.

## Connection Management

### max_connections

The default max_connections value of 100 is suitable for many workloads. However, each connection consumes approximately 10MB of RAM. For high-connection scenarios, consider using a connection pooler like PgBouncer rather than increasing max_connections extensively.

### Connection Pooling with PgBouncer

PgBouncer operates in three modes: session pooling (default), transaction pooling (recommended for most applications), and statement pooling (most aggressive, limited feature support). Transaction pooling allows connections to be returned to the pool between transactions, dramatically reducing the number of actual database connections needed.

Configuration example for PgBouncer:
- pool_size: Set to 2x the number of CPU cores available to PostgreSQL
- max_client_conn: Can be set much higher than PostgreSQL's max_connections
- server_idle_timeout: 600 seconds to clean up idle server connections

## Query Optimization

### EXPLAIN ANALYZE

The EXPLAIN ANALYZE command is the primary tool for understanding query performance. It executes the query and shows the actual execution plan with timing information. Key metrics to examine include actual time, rows processed, and the number of loops for each operation.

Important plan node types:
- Seq Scan: Full table scan, expensive for large tables
- Index Scan: Uses an index to find rows, generally faster
- Index Only Scan: Reads data directly from the index, fastest for covered queries
- Hash Join: Builds a hash table of one relation, probes with the other
- Merge Join: Sorts both relations and merges them, efficient for pre-sorted data
- Nested Loop: For each row in one relation, scans the other relation

### Indexing Strategies

B-tree indexes are the default and most common type, suitable for equality and range queries. GIN (Generalized Inverted Index) indexes are ideal for full-text search, JSONB containment queries, and array operations. GiST (Generalized Search Tree) indexes support geometric data types and full-text search. BRIN (Block Range Index) indexes are efficient for large tables where data is naturally ordered.

Partial indexes are indexes built over a subset of a table defined by a conditional expression. They are smaller and faster than full indexes. For example, creating an index only on rows where a status column equals 'active' can significantly improve query performance for queries filtering on that condition.

### Vacuuming and Maintenance

VACUUM reclaims storage occupied by dead tuples. Autovacuum should always be enabled in production. Key autovacuum parameters include:
- autovacuum_vacuum_threshold: Minimum number of dead tuples before autovacuum (default: 50)
- autovacuum_vacuum_scale_factor: Fraction of table size to add to threshold (default: 0.2)
- autovacuum_analyze_threshold: Minimum number of changed tuples before autoanalyze (default: 50)

For large tables, consider reducing autovacuum_vacuum_scale_factor to 0.01-0.05 to trigger vacuuming more frequently. VACUUM FULL rewrites the entire table, is very slow, and requires an exclusive lock, so it should rarely be used in production.

## WAL (Write-Ahead Logging) Configuration

### wal_level

Set to 'replica' for streaming replication or 'logical' for logical replication. The default 'replica' level is appropriate for most setups.

### max_wal_size and min_wal_size

max_wal_size controls the maximum size of WAL files between automatic checkpoints. Increasing this value (e.g., to 4GB) can improve write-heavy workload performance by reducing checkpoint frequency. min_wal_size determines the minimum size of WAL files retained for recycling.

### checkpoint_completion_target

This parameter controls how quickly checkpoints complete by spreading the checkpoint I/O over this fraction of the time between checkpoints. The default of 0.9 is generally appropriate, allowing 90% of the checkpoint interval for completing the checkpoint.

## Monitoring and Diagnostics

### pg_stat_statements

The pg_stat_statements extension tracks planning and execution statistics of all SQL statements executed. It is essential for identifying slow queries and understanding query patterns. Key columns include calls (number of executions), mean_exec_time, total_exec_time, and rows (total rows returned).

Enable it by adding 'pg_stat_statements' to shared_preload_libraries and creating the extension:
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

### pg_stat_activity

The pg_stat_activity view shows information about current database connections and their activity. Important columns include state (active, idle, idle in transaction), wait_event_type, wait_event, and query. Use this to identify long-running queries, connection leaks, and lock contention.

## Replication

### Streaming Replication

PostgreSQL supports asynchronous and synchronous streaming replication. Asynchronous replication provides near-real-time replication with minimal performance impact on the primary. Synchronous replication ensures that committed transactions are replicated to at least one standby before confirming the commit, providing stronger data durability guarantees at the cost of higher latency.

### Read Replicas

Read replicas can significantly improve read performance by distributing read queries across multiple servers. Hot standby servers can serve read-only queries while replicating from the primary. Application-level connection routing or tools like pgpool-II can direct read queries to replicas and write queries to the primary.

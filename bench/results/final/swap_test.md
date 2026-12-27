# M0.3 Swap Test (threads4)

| Round | Model | Load to /health (s) | Idle RSS (MB) | Sys Avail After (MB) | Leftover PIDs |
|---:|---|---:|---:|---:|---|
| 1 | 1.7b | 1.96 | 699.6 | 2379.1 | [] |
| 1 | 4b | 2.41 | 1344.2 | 1808.9 | [] |
| 2 | 1.7b | 1.52 | 700.2 | 2485.2 | [] |
| 2 | 4b | 1.99 | 1344.1 | 1855.6 | [] |
| 3 | 1.7b | 1.95 | 700.3 | 2500.4 | [] |
| 3 | 4b | 1.93 | 1344.0 | 1883.9 | [] |

- **1.7B median load time:** `1.95s`
- **4B median load time:** `1.99s`
- **1.7B warm file cache faster?:** no / negligible (load 1=1.96s -> loads 2/3 median=1.73s)
- **4B warm file cache faster?:** yes (load 1=2.41s -> loads 2/3 median=1.96s, faster by 0.45s)
- **Leftover `llama-server` PIDs at exit:** `[]`

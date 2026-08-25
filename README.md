# Concurrent Build Scheduler

A lightweight **concurrent build scheduling system written in Python**. The project models build tasks as a dependency graph and executes independent tasks in parallel while respecting dependency constraints and configurable CPU/RAM resource limits.

The scheduler includes a custom thread pool, resource management, task state tracking, shell/Python action execution, and an interactive command-line interface.

## Features

* Dependency-based build scheduling
* Concurrent task execution
* Custom thread pool implementation
* CPU and RAM resource-aware scheduling
* JSON-based build configuration
* Shell command execution
* Python function execution
* Build target selection
* Task state tracking
* Build statistics
* Build cancellation
* Generated file cleanup
* Error tracking for failed tasks

## How It Works

Each build task is represented as a node in a dependency graph.

A node can contain:

* dependencies on other nodes
* an action to execute
* input files
* output files
* required CPU resources
* required RAM resources

Tasks can be in one of the following states:

```text
PENDING
READY
RUNNING
DONE
FAILED
```

When a build is started, the scheduler determines all dependencies required for the selected target.

A task becomes `READY` once all of its dependencies have completed. Before execution, the scheduler also checks whether enough configured CPU and RAM capacity is available.

Independent tasks can therefore execute simultaneously as long as both their dependency and resource requirements are satisfied.

## Architecture

The application consists of several main components.

### Graph

Stores build nodes, dependencies, configured targets, resource capacity, and reverse dependency relationships.

The graph is loaded from a JSON configuration file.

### Planner

Each build request creates a planner responsible for determining which nodes are required for the selected target and which tasks are ready to execute.

The planner submits executable tasks to the global worker pool.

### RafThreadPool

A custom thread pool implementation used for concurrent task execution.

The current implementation creates **4 worker threads** that consume tasks from a thread-safe queue.

### ResourceRegistry

Provides thread-safe tracking of logical CPU and RAM resources.

Before a task starts, its requested resources are reserved. They are released after the task finishes.

> CPU and RAM values represent logical scheduling capacity defined in the JSON configuration. They are not measurements of actual operating system resource usage.

### Future

A small Future-like abstraction is used to store asynchronous task results or exceptions and signal when execution has completed.

## Project Structure

```text
ConcurrentBuildScheduler/
│
├── prvi_projekat.py   # Main scheduler implementation and CLI
├── example.json       # Example build configuration
└── README.md
```

## Requirements

* Python 3.8+
* No external Python dependencies

The project uses only modules from the Python standard library.

## Installation

Clone the repository:

```bash
git clone https://github.com/Vaske10024/ConcurrentBuildScheduler.git
cd ConcurrentBuildScheduler
```

Run the application:

```bash
python prvi_projekat.py
```

On some systems you may need to use:

```bash
python3 prvi_projekat.py
```

## Usage

After starting the application, the interactive CLI becomes available:

```text
Komande: load <json> build <target> stats describe <node_id> clean cancel exit
```

A typical workflow is:

```text
> load example.json
> build all
> stats
> describe slow_c
> exit
```

## Available Commands

### Load configuration

```text
load <json>
```

Loads a build graph from a JSON file.

Example:

```text
load example.json
```

---

### Start a build

```text
build <target>
```

Starts a planner for the selected build target.

Example:

```text
build all
```

The scheduler automatically determines the dependencies needed to build the target.

---

### Display statistics

```text
stats
```

Displays information about the current scheduler state, including:

* number of nodes
* number of nodes in each state
* used and total CPU capacity
* used and total RAM capacity
* active thread pool workers
* active planners

Example output:

```text
Num Nodes: 4
States: PENDING=1, READY=1, RUNNING=2, DONE=0, FAILED=0
CPU: 4.0/4.0   RAM: 2.0/4.0
Active pool threads: 2
Active planers: 1
```

---

### Describe a node

```text
describe <node_id>
```

Displays detailed information about a build node.

Example:

```text
describe slow_c
```

Information includes:

```text
state
dependencies
inputs
outputs
CPU requirements
RAM requirements
last error
```

---

### Cancel builds

```text
cancel
```

Stops active planners and terminates queued work.

A new worker pool is created afterwards so that additional builds can be started.

---

### Clean generated files

```text
clean
```

Deletes files listed as node outputs and resets node states.

The command asks for confirmation before removing files.

```text
Da li ste sigurni? da/ne
```

Cleaning is not allowed while a build is currently running.

---

### Exit

```text
exit
```

Stops active scheduling, closes the worker pool, and exits the application.

## Configuration File

Build graphs are defined using JSON.

Basic structure:

```json
{
  "capacity": {
    "CPU": 4,
    "RAM": 4
  },

  "targets": [
    "all"
  ],

  "nodes": [
    {
      "id": "task_a",
      "deps": [],
      "action": {
        "type": "shell",
        "cmd": "python script.py"
      },
      "inputs": [],
      "outputs": [
        "output.txt"
      ],
      "resources": {
        "CPU": 1,
        "RAM": 1
      }
    }
  ]
}
```

### Capacity

```json
"capacity": {
  "CPU": 4,
  "RAM": 4
}
```

Defines the maximum logical resources that can be allocated to concurrently running tasks.

For example, if the scheduler has:

```text
CPU = 4
RAM = 4
```

two independent tasks requiring:

```text
CPU = 2
RAM = 1
```

can execute simultaneously.

## Node Definition

Each node can contain the following fields:

| Field       | Description                               |
| ----------- | ----------------------------------------- |
| `id`        | Unique task identifier                    |
| `deps`      | Tasks that must complete before this task |
| `action`    | Action executed by the node               |
| `inputs`    | Input files used by the task              |
| `outputs`   | Files generated by the task               |
| `resources` | CPU and RAM required for execution        |

Example:

```json
{
  "id": "compile",
  "deps": ["generate"],
  "action": {
    "type": "shell",
    "cmd": "python compile.py"
  },
  "inputs": ["generated.txt"],
  "outputs": ["compiled.txt"],
  "resources": {
    "CPU": 2,
    "RAM": 1
  }
}
```

## Action Types

Two action types are currently supported.

### Shell Action

Executes a shell command using Python's `subprocess` module.

```json
"action": {
  "type": "shell",
  "cmd": "python script.py"
}
```

### Python Action

Calls a Python function dynamically.

The function must be specified using:

```text
module:function
```

Example:

```json
"action": {
  "type": "py",
  "func": "tools:compile_project",
  "args": ["input.txt", "output.txt"]
}
```

This corresponds to:

```python
from tools import compile_project

compile_project("input.txt", "output.txt")
```

A node can also have no action:

```json
"action": null
```

This is useful for aggregate targets whose purpose is only to depend on other tasks.

## Example Dependency Graph

The included `example.json` effectively creates the following graph:

```text
slow_a ──┐
         ├──> slow_c ──> all
slow_b ──┘
```

`slow_a` and `slow_b` have no dependencies, so they can run concurrently.

`slow_c` waits until both have completed.

Finally, `all` depends on `slow_c` and represents the final target.

With configured capacity:

```text
CPU = 4
RAM = 4
```

and both initial tasks requiring:

```text
CPU = 2
RAM = 1
```

the scheduler can execute both tasks at the same time.

## Concurrency

The scheduler uses Python threads and a shared thread-safe task queue.

The execution flow is approximately:

```text
JSON Configuration
        │
        ▼
 Dependency Graph
        │
        ▼
      Planner
        │
        ├── Check dependencies
        │
        ├── Check CPU/RAM availability
        │
        ▼
   READY tasks
        │
        ▼
  RafThreadPool
   ┌────┼────┬────┐
   ▼    ▼    ▼    ▼
Worker Worker Worker Worker
```

Synchronization is implemented using primitives such as:

* `threading.Thread`
* `threading.Lock`
* `threading.Condition`
* `threading.Event`
* `queue.Queue`

This allows multiple worker threads and planners to safely coordinate access to shared scheduler state.

## Authors

**Jovan Petrovic**
115/2024 SI

**Vasilije Stankovic**
100/2024 SI

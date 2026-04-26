import json
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Optional, List, Dict, Set
from unittest import expectedFailure
import shlex

class UnknownTarget(Exception):
    "Taj cvor ne postoji u grafu"
    pass

class InvalidJson(Exception):
    "Neispravan Json"
    pass

class PoolClosed(RuntimeError):
    "pool is closed"
    pass



#Stanja stateova
class NodeState(Enum):
        PENDING = auto()
        READY = auto()
        RUNNING = auto()
        DONE = auto()
        FAILED = auto()




#Resursi za pojedini proces
@dataclass(frozen=True)
class Resources:
    CPU: float =0.0
    RAM: float = 0.0


    def does_it_fit(self,cap: "Resources") -> bool:

        if((self.CPU <=cap.CPU)and (self.RAM <=cap.RAM)):
            return True
        else:
            return False
    #overide za plus bukv
    def __add__(self, other: "Resources") -> "Resources":
        return Resources(self.CPU + other.CPU, self.RAM + other.RAM)

    #overide za minus
    def __sub__(self, other: "Resources") -> "Resources":
        return Resources(self.CPU - other.CPU, self.RAM - other.RAM)


@dataclass(frozen=True)
class Action:
        type: str
        cmd: Optional[str]=None
        func: Optional[str]=None
        args: Optional[List[str]]=None




@dataclass
class Node:
    id: str
    deps: List[str] = field(default_factory=list)
    action: Optional[Action]=None
    inputs: List[str]= field(default_factory=list)  #fajlovi koje node koristi
    outputs: List[str]= field(default_factory=list) #fajlovi koje node proizvodi
    resources: Resources= field(default_factory=Resources)

    state: NodeState=NodeState.PENDING
    unmet_deps: int=0
    last_error: Optional[str] = None



class Graph:
    def __init__(self):
        self.nodes: Dict[str,Node] = {}   #Mapa svih nodova koji imamo u graf
        self.targets: Set[str] =set()  #target definisan u json fajl i kao cilj do kog idemo
        self.capacity: Resources =Resources(0,0) #koliko nas graf ima kapaciti ukupno iz json
        self.rev_edges: Dict[str,List[str]]={}    # bukv kao imamo node i onda listu ostalih nodova



    def load_file_json(self,path:str):
        p = Path(path)
        if not p.exists():
            print(f"Fajl ne postoji: {path}")
            raise InvalidJson(f"Datotteka ne postoji: {path}")
        try:
            data= json.loads(p.read_text())
        except Exception as e:
            raise InvalidJson(f"Datotteka ne postoji")


        #Uzmemo kapacity
        capacity= data.get("capacity")
        if not capacity:
            raise InvalidJson("Nedostaje capacity")

        self.capacity = Resources(
            CPU=float(capacity.get("CPU",0)),
            RAM= float(capacity.get("RAM",0))
        )

        #targetoi
        targetsFejk= data.get("targets",[])

        targets_clean = []
        for t in targetsFejk:
            clean = str(t).strip()
            targets_clean.append(clean)
        self.targets= set(targets_clean)


        #nodeovi
        nodes_tekst= data.get("nodes")
        if not nodes_tekst:
            raise InvalidJson("Nedojstaju nodes")


        nodes: Dict[str, Node] = {}
        #Pravimo node objekti od node tekst
        for node in nodes_tekst:
            node_id= str(node.get("id","")).strip()
            if not node_id:
                raise InvalidJson("Nema id-a za node")

            deps = []
            for d in node.get("deps", []):
                deps.append(str(d).strip())


            act = None

            action1= node.get("action")
            if action1 is not None:
                a_type=str(action1.get("type","")).strip()
                if a_type == "shell":
                    act=Action(type="shell",cmd = action1.get("cmd"))
                elif a_type =="py":
                    act=Action(
                        type="py",
                        func=action1.get("func"),
                        args=action1.get("args",[]),

                    )
                else:
                    raise InvalidJson(f"Nepodrzan action type za node {node_id}:{a_type}")

            inputs = []
            for i in node.get("inputs", []):
                inputs.append(str(i).strip())

            outputs = []
            for o in node.get("outputs", []):
                outputs.append(str(o).strip())


            resourcesFejk= node.get("resources",{})
            resourcesNovi = Resources(
                CPU=float(resourcesFejk.get("CPU",0)),
                RAM=float(resourcesFejk.get("RAM",0)),
            )

            n= Node(
                id= node_id,
                deps=deps,
                action=act,
                inputs=inputs,
                outputs=outputs,
                resources=resourcesNovi,
                state=NodeState.PENDING,
                unmet_deps=len(deps),
            )
            nodes[node_id]=n


            #provera da li imamo dovoljno resursa
        for n in nodes.values():
            if not n.resources.does_it_fit(self.capacity):
                raise InvalidJson(
                    "Nema dovoljno resursa"
                )


            # logika za podesavanje ivice

        reversed_graph = {}
        for node_id in nodes.keys():
            reversed_graph[node_id] = []


                #pravimo reversovani kgraf, za svaki node u grafu gledamo njegove zavisnosti,
                # i ako je taj dependenski u grafu dodajemo trenutni kao njegovo dete.

        for node in nodes.values():
            for dep_id in node.deps:
                if dep_id in reversed_graph:
                    reversed_graph[dep_id].append(node.id)


        self.rev_edges=reversed_graph
        self.nodes= nodes


        #nadji mi sve sto treba da resim da dodjem do target
    def search_backwards(self,target_id: str) -> Set[str]:

        if target_id not in self.nodes:
            raise UnknownTarget(f"Unknown target: {target_id}")



        visited = set()

        stack = [target_id]

        while len(stack) >0:

            current = stack.pop()

            if current in visited:
                continue

            visited.add(current)
            current_node = self.nodes[current]


            for dep_id in current_node.deps:
                if dep_id in self.nodes:
                    stack.append(dep_id)

        return visited


import threading
from typing import Tuple

class ResourceRegistry:

    def __init__(self,capacity: Resources):
        self.capacity= capacity
        self.used= Resources(0.0,0.0)
        self._lock= threading.Lock()


        


    #rezervisanje resursa
    def try_to_reserve(self,need:Resources)-> bool:

        with self._lock:
            new_cpu= self.used.CPU+ need.CPU
            new_ram = self.used.RAM + need.RAM

            if((new_cpu <= self.capacity.CPU) and (new_ram<=self.capacity.RAM)):
                self.used= Resources(new_cpu,new_ram)
                return True
            else:
                return False


    #oslobadnaje resursa
    def release(self,amount:Resources):
        with self._lock:
            self.used= Resources(self.used.CPU - amount.CPU, self.used.RAM-amount.RAM)



    def current_state(self) -> Tuple[Resources, Resources]:

        with self._lock:
            return (Resources(self.capacity.CPU, self.capacity.RAM), Resources(self.used.CPU,self.used.RAM))



import queue
from dataclasses import dataclass
from typing import Callable, List, Tuple, Optional, Any
from typing import Any, Callable, Tuple
import threading
import queue
import time
import subprocess
import importlib
from types import SimpleNamespace


class Future:
    def __init__(self):
        self._done = threading.Event()  #koristimo da blokiramo dok se zadatak ne zavrsi
        self._res = None   #cuva rezultat
        self._exc: Optional[BaseException] = None #cuva gresku
        self._lock = threading.Lock()



    def is_it_done(self)->bool:
        return self._done.is_set() #vraca true ako je zadatak gotov



    #vraca rezultat il ceka dazavrsi
    def result(self,timeout: Optional[float] = None) ->Any:
        if not self._done.wait(timeout):
            raise TimeoutError("Cekam da zavrsi")
        if self._exc is not None:
            raise self._exc
        return self._res



    #Vraca gresku ako se desila ili none ako je uspelo
    def exception(self,timeout: Optional[float]=None)->Optional[BaseException]:
        if not self._done.wait(timeout):
            raise TimeoutError("Cekamo dazavrsi")
        return self._exc



    #postavi rezulat i obavesti svi koji cekaju
    def set_result(self,value: Any):
        with self._lock:
            self._res = value
            self._done.set()


    #Postavlja gresku
    def set_exception(self,exc:BaseException):

        with self._lock:
            self._exc=exc
            self._done.set()



@dataclass
class _Task:

    function: Callable[...,Any]
    args: Tuple[Any,...]
    callback:Optional[Callable[...,None]]
    callback_args:Tuple[Any,...]
    err_callback: Optional[Callable[..., None]]
    err_args: Tuple[Any,...]
    fut:Future


class CancelledError(RuntimeError):
    pass


class RafThreadPool:

    def __init__(self,num_workers: int):
        if num_workers<= 0:
            raise ValueError("num_workers mora biti >0")


        #task queue queue.Queue je threadsafe , njega dele sve niti u thread poolu
        self._tasks: "queue.Queue[Optional[_Task]]" = queue.Queue()
        self._workers: List[threading.Thread] =[]  #lista svih radnih niti
        self._closed= False
        self._terminated= False
        self._lock = threading.Lock()
        self._active= 0
        self._start_workers(num_workers)

    def _start_workers(self,n: int):  
        for i in range(n):
            t = threading.Thread(target=self._worker_loop, name=f"Nit {i}", daemon=True)
            t.start()
            self._workers.append(t)


    def _inc_active(self):
        with self._lock:
            self._active+=1


    def _dec_active(self):
        with self._lock:
            self._active -=1


    def _worker_loop(self):
        while True:
            try:
                task = self._tasks.get(timeout=0.5)
            except queue.Empty:
                if self._terminated:
                    return
                if self._closed and self._tasks.empty():
                    return
                continue

            if task is None:
                return

            self._inc_active()

            
            try:
                try:
                    result= task.function(*task.args)
                except BaseException as ex:
                    task.fut.set_exception(ex)
                    if task.err_callback:
                        try:
                            task.err_callback(ex, *task.err_args)
                        except Exception:
                            pass
                else:
                    task.fut.set_result(result)
                    if task.callback:
                        try:
                            task.callback(result, *task.callback_args)
                        except Exception as _cb_ex:
                            task.fut.set_exception(_cb_ex)
                            if task.err_callback:
                                try:
                                    task.err_callback(_cb_ex,*task.err_args)
                                except Exception:
                                    pass
            finally:
                self._dec_active()
                self._tasks.task_done()


    def apply_async(self, func: Callable[...,Any], args: Tuple[Any, ...]= (),
                    callback:Optional[Callable[...,None]]=None, callback_args: Tuple[Any,...]= (),
                    err_callback: Optional[Callable[...,None]] = None, err_args: Tuple[Any,...] =(),
                    ) -> Future:

        with self._lock:
            if self._terminated:
                raise PoolClosed("pool is terminated")
            if self._closed:
                raise RuntimeError("pool is closed")


        fut = Future()


        task = _Task(
            function=func,
            args=args,
            callback=callback,
            callback_args=callback_args,
            err_callback=err_callback,
            err_args=err_args,
            fut=fut,
        )
        self._tasks.put(task)
        return fut

    def close(self):

        with self._lock:
            self._closed = True


    def join(self):  #Blokira sve niti dok ne zavrse

        self._tasks.join()

        with self._lock:
            pending = 0
            for t in self._workers:
                if t.is_alive():
                    pending += 1

            for i in range(pending):
                self._tasks.put(None)

            for t in self._workers:
                t.join()

    def terminate(self):


        with self._lock:
            self._terminated=  True
            self._closed = True


        drained: List[_Task] = []
        while True:

            try:
                item=self._tasks.get_nowait()
            except queue.Empty:
                break

            if item is not None:
                drained.append(item)

            self._tasks.task_done()


        for task in drained:
            try:
                error= CancelledError("zadatak je terminisan")
                task.fut.set_exception(error)

                if task.err_callback:
                    try:
                        task.err_callback(error, *task.err_args)
                    except Exception:
                        pass

            except Exception:
                pass

        for i in self._workers:
            self._tasks.put(None)


        for t in self._workers:
            t.join()

    def num_active(self) -> int:
        with self._lock:
            return self._active

    def is_closed(self)->bool:
        with self._lock:
            if(self._closed or self._terminated):
                return True
            else:
                return False




# treba nam posle za planer
# shell vraca returncode 0 ok
# py vraca rezultat pozvane funkcije

def execute_action(action: Action)-> int:

    if action is None:
        return 0

    if action.type == "shell":
        if not action.cmd:
            raise ValueError("shell action bez cmd")

        proc = subprocess.run(action.cmd, shell=True, capture_output=True, text=True)
        return proc.returncode

    if action.type== "py":

        if not action.func:
            raise ValueError("py action bez func imena")

        if ":" not in action.func:
            raise ValueError("py action func mora biti oblika modul:funkcija")

        modul, funkcija = action.func.split(":",1)
        modul = importlib.import_module(modul)

        funkcija_implement = getattr(modul,funkcija)

        args= action.args or []
        return funkcija_implement(*args)

    raise ValueError(f"Nepoznat action.type: {action.type}")


def execute_node(node: Node) ->int:

    if node.action is None:
        return 0
    return execute_action(node.action)



    # znaci pronadje onaj koji nema zavisnosti i posalje ga u globalni queue da se izvrsi



SCHED_CV = threading.Condition()

GLOBAL_POOL= RafThreadPool(num_workers=4)

class Planer(threading.Thread):

    _active_planers_lock = threading.Lock()
    _active_planers: int =0


    def __init__(self, graph:Graph, registry: "ResourceRegistry", target_id: str, out_q:"queue.Queue[str]"):
        super().__init__(daemon=True, name= f"Planer[{target_id}]")
        self.graph= graph
        self.registry= registry
        self.target_id = target_id
        self.out_q = out_q
        self.scope: Set[str] =set()
        self._stopped =False


    @classmethod
    def inc_active(cls):
        with cls._active_planers_lock:
            cls._active_planers+=1

    @classmethod
    def dec_active(cls):
        with cls._active_planers_lock:
            cls._active_planers-=1


    @classmethod
    def num_active(cls)-> int:
        with cls._active_planers_lock:
            return cls._active_planers



    def stop(self):
        self._stopped= True

        with SCHED_CV:
            SCHED_CV.notify_all()


    def _on_done(self,_result:Any, node_id:str):

        with SCHED_CV:
            node = self.graph.nodes[node_id]
            node.state=NodeState.DONE
            node.last_error=None

            #oslobodimo resursi sto je drzao
            self.registry.release(node.resources)

            for succ_id in self.graph.rev_edges.get(node_id, []):
                succ= self.graph.nodes[succ_id]
                succ.unmet_deps-=1

                if ((succ.unmet_deps==0) and (succ.state == NodeState.PENDING)):
                    succ.state=NodeState.READY

                SCHED_CV.notify_all()


    def _on_fail(self,exc: BaseException, node_id: str):

        with SCHED_CV:
            node=self.graph.nodes[node_id]
            node.state=NodeState.FAILED
            node.last_error=str(exc)

            self.registry.release(node.resources)


            for node_naslednik in self.graph.rev_edges.get(node_id, []):
                if node_naslednik in self.scope:
                    naslednik = self.graph.nodes[node_naslednik]

                    if naslednik.state in (NodeState.PENDING, NodeState.READY, NodeState.RUNNING):
                        naslednik.state= NodeState.FAILED
                        naslednik.last_error = f"Dependency {node_id} failed"

            SCHED_CV.notify_all()

    def run(self):
        Planer.inc_active()
        try:

            #Nadjemo scope
            try:
                self.scope= self.graph.search_backwards(self.target_id)
            except UnknownTarget as e:
                self.out_q.put(str(e))
                return

            with SCHED_CV:
                for node_id in self.scope:

                    n = self.graph.nodes[node_id]

                    if((n.unmet_deps==0) and n.state==NodeState.PENDING):
                        n.state=NodeState.READY


            while True:
                if self._stopped:
                    self.out_q.put(f"[{self.name}] Zaustaveljn")
                    return


                #Gledmao da li su svi ili done ili failed
                with SCHED_CV:
                    all_done_or_failed = True
                    for nid in self.scope:
                        node_state = self.graph.nodes[nid].state
                        if node_state not in (NodeState.DONE, NodeState.FAILED):
                            all_done_or_failed = False
                            break

                    if all_done_or_failed:
                        break

                dispatched_any = False
                ready_list: List[Node] =[]

                with SCHED_CV:
                    for node_id in self.scope:
                        n =self.graph.nodes[node_id]
                        if n.state== NodeState.READY:
                            ready_list.append(n)

                for n in ready_list:
                    with SCHED_CV:
                        if n.state!=NodeState.READY:
                            continue

                        can_go= self.registry.try_to_reserve(n.resources)
                        if not can_go:
                            continue

                        n.state= NodeState.RUNNING


                    GLOBAL_POOL.apply_async(
                        func=execute_node,
                        args=(n,),
                        callback=self._on_done,
                        callback_args=(n.id,),
                        err_callback=self._on_fail,
                        err_args=(n.id,),
                    )
                    dispatched_any=True
                    self.out_q.put(f"[{self.name}] RUN: {n.id} (CPU={n.resources.CPU},RAM={n.resources.RAM})")

                if not dispatched_any:
                    with SCHED_CV:
                        SCHED_CV.wait(timeout=0.5)

            target_node= self.graph.nodes[self.target_id]
            if target_node.state ==NodeState.PENDING:
                if any(self.graph.nodes[d].state == NodeState.FAILED for d in target_node.deps):
                    target_node.state= NodeState.FAILED
                    target_node.last_error= "Some dependency failed"

                elif target_node.unmet_deps== 0:
                    target_node.state=NodeState.DONE


            self.out_q.put(f"[{self.name}] Završen build za target '{self.target_id}'.")
        finally:
            Planer.dec_active()



class SystemState:

    def __init__(self):
        self.graph= Graph()

        self.registry: Optional[ResourceRegistry] = None
        self.out_q: "queue.Queue[str]" = queue.Queue()
        self._planers_lock=threading.Lock()
        self._planers: List[Planer]=[]



    def load(self,json_path:str):

        self.graph.load_file_json(json_path)

        self.registry= ResourceRegistry(self.graph.capacity)


        self.out_q.put(f"Ucitan graf iz: {json_path} (CPU={self.graph.capacity.CPU}, RAM={self.graph.capacity.RAM})")

        if self.graph.targets:
            self.out_q.put(f"Targets: {', '.join(sorted(self.graph.targets))}")


    def start_build(self,target_id:str):
        if self.registry is None:
            self.out_q.put("Nema ucitanog grafa. Prvo se kuca load putanja.json")
            return

        if target_id not in self.graph.nodes:
            self.out_q.put("Target errors")
            return


        p = Planer(self.graph,self.registry,target_id, self.out_q)
        with self._planers_lock:
            self._planers.append(p)

        p.start()
        self.out_q.put(f"Pokrenut planer za target: {target_id}")



    #Zaustavi sva nova zakazivanja, zadaci koji su pokrenuti se i dalje izvrsavaju
    def cancel(self):
        with self._planers_lock:
            for p in self._planers:
                p.stop()

        try:
            GLOBAL_POOL.terminate()
        except Exception as e:
            self.out_q.put(f"Greska pri terminate(): {e}")

        globals()["GLOBAL_POOL"] = RafThreadPool(num_workers=4)
        with self._planers_lock:
            self._planers=[]
        self.out_q.put("Cancel zavrsen: prekinuto zakazivanje, kreiran nov pool.")


    def active_planers(self) -> int:
        return Planer.num_active()


# stats – ispisi: broj cvorova; broj po stanjima PENDING/READY/RUNNING/DONE/FAILED;
#trenutno zauzeti CPU/RAM; broj aktivnih niti (num active); broj aktivnih planera.


    def stats(self):
        nodes= list(self.graph.nodes.values())
        counts = {}
        for s in NodeState:
            counts[s] = 0

        for n in nodes:
            counts[n.state]= counts.get(n.state,0)+1


        cpu_used= 0.0
        cpu_cap= 0.0

        ram_used=0.0
        ram_cap=0.0

        if self.registry:
            cap, used= self.registry.current_state()

            cpu_cap= cap.CPU
            ram_cap= cap.RAM

            cpu_used=used.CPU
            ram_used=used.RAM

            self.out_q.put(f"Num Nodes: {len(nodes)}")

            #za svaki state stat
            state_order = [
                NodeState.PENDING,
                NodeState.READY,
                NodeState.RUNNING,
                NodeState.DONE,
                NodeState.FAILED,
            ]

            state_strings = []
            for st in state_order:
                count = counts.get(st, 0)
                state_strings.append(f"{st.name}={count}")

            message = "States: " + ", ".join(state_strings)
            self.out_q.put(message)


            self.out_q.put(f"CPU: {cpu_used}/{cpu_cap}   RAM: {ram_used}/{ram_cap}")
            self.out_q.put(f"Active pool threads: {GLOBAL_POOL.num_active()}")
            self.out_q.put(f"Active planers: {self.active_planers()}")


    def describe(self, node_id: str):

        if node_id not in self.graph.nodes:
            self.out_q.put(f"Unknown target: {node_id}")
            return

        n= self.graph.nodes[node_id]

        self.out_q.put(
            "\n".join([
                f"Node {n.id}",
                f"  state: {n.state.name}",
                f"  deps: {n.deps}",
                f"  inputs: {n.inputs}",
                f"  outputs: {n.outputs}",
                f"  resources: CPU={n.resources.CPU}, RAM={n.resources.RAM}",
                f"  last_error: {n.last_error}",
            ])
        )

    def clean(self):

        if self.active_planers()>0:
            self.out_q.put("Ne moze clean dok je build u toku")
            return



        self.out_q.put("Da li ste sigurni? da/ne")

        answer = input().strip().lower()
        if answer not in ("da"):
            self.out_q.put("Clean otkazan.")
            return



        removed = 0

        for n in self.graph.nodes.values():
            for p in n.outputs:
                try:
                    Path(p).unlink(missing_ok=True)
                    removed+=1
                except Exception:
                    pass

        for n in self.graph.nodes.values():
            n.state= NodeState.PENDING
            n.unmet_deps=len(n.deps)
            n.last_error=None

        if self.registry is not None:
            self.registry = ResourceRegistry(self.graph.capacity)

        self.out_q.put(f"Clean gotovo. Uklonjeno {removed} fajlova")



    def exit(self):
        if self.active_planers()>0:
            self.cancel()

        try:
            GLOBAL_POOL.close()
            GLOBAL_POOL.join()

        except Exception as e:
            self.out_q.put(f"Greska pri gasenju poola {e}")

        self.out_q.put("Gasenje gotovo")



class CommandThread(threading.Thread):


    def __init__(self,sys_state:SystemState, line:str):
        super().__init__(daemon=True)
        self.sys=sys_state
        self.line=line.strip()


    def run(self):
        try:
            if not self.line:
                return
            parts=  self.line.split()
            cmd= parts[0].lower()


            if (cmd=="load" and len(parts)>=2):
                self.sys.load(parts[1])

            elif(cmd=="build" and len(parts)>=2):
                self.sys.start_build(parts[1])

            elif(cmd=="stats"):
                self.sys.stats()

            elif(cmd=="describe" and len(parts)>=2):
                self.sys.describe(parts[1])
            elif(cmd== "clean"):
                self.sys.clean()

            elif(cmd=="cancel"):
                if self.sys.active_planers()==0:
                    self.sys.out_q.put("Nijedan build nije u toku.")
                else:
                    self.sys.cancel()

            elif(cmd=='exit'):
                self.sys.exit()

            else:
                self.sys.out_q.put("Nepoznata komanda")
        finally:
            self.sys.out_q.put(None)


def run_cli():
    sys_state= SystemState()

    print("Komande:    load <json>    build <target>    stats     describe <node_id>     clean     cancel     exit")

    while 1:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            line = "exit"
            print()

        th= CommandThread(sys_state,line)
        th.start()


        while True:
            msg= sys_state.out_q.get()
            if msg is None:
                break
            print(msg)

        if line and  line.split()[0].lower() == "exit":
            break


if __name__ == "__main__":
    run_cli()

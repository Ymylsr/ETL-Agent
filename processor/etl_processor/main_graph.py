from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from common.config.settings import CONTROL
from processor.etl_processor.nodes.node_plan import clarify, compile_plan, intent
from processor.etl_processor.state import ETLGraphState


def build_graph(saver):
    graph = StateGraph(ETLGraphState)
    graph.add_node("parse", intent)
    graph.add_node("clarify", clarify)
    graph.add_node("compile", compile_plan)
    graph.add_edge(START, "parse")
    graph.add_edge("parse", "clarify")
    graph.add_edge("clarify", "compile")
    graph.add_edge("compile", END)
    return graph.compile(checkpointer=saver)


def invoke(project, actor, thread, data, resume=False):
    # 三元组避免不同项目、不同用户共享 Checkpoint。
    config = {"configurable": {"thread_id": f"{project}:{actor}:{thread}"}}
    with PostgresSaver.from_conn_string(CONTROL) as saver:
        graph = build_graph(saver)
        output = graph.invoke(Command(resume=data) if resume else data, config=config)
        if output.get("__interrupt__"):
            return dict(prompt=output["__interrupt__"][0].value)
        return dict(artifact=output["artifact"], errors=output["errors"])

import os
import json
import re
import logging
from typing import Annotated, TypedDict, Union, List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

from sqlmodel import Field as SQLField, SQLModel, create_engine, Session, select, or_, func
from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage

#Database config

class StudentSurvey(SQLModel, table=True):
    """
    Database schema for student surveys. 
    This MUST match the AWS RDS table structure for successful SQL operations.
    Includes 13 fields + ID as per project requirements.
    """
    id: Optional[int] = SQLField(default=None, primary_key=True)
    firstName: str
    lastName: str
    streetAddress: str
    city: str
    state: str
    zip: str
    telephone: str
    email: str
    dateOfSurvey: str
    likedMost: str
    interestSource: str
    recommendation: str
    comments: str

# AWS RDS Connection String with URL-encoded password characters
mysql_url = "mysql+pymysql://admin:Swesai%259702@swe-project-db.ctjzkt5fpkww.us-east-1.rds.amazonaws.com:3306/survey_db"
engine = create_engine(mysql_url, echo=False, pool_pre_ping=True)

#configuration and state definitions

class AgentState(TypedDict):
    """
    The central memory object for the LangGraph Orchestrator.
    Maintains the state of the conversation and the database operations.
    """
    messages: List[BaseMessage]
    intent: str
    draft_survey: dict
    target_id: Optional[int]
    confirmed: bool

REQUIRED_FIELDS = [
    "firstName", "lastName", "streetAddress", "city", 
    "state", "zip", "telephone", "email", "dateOfSurvey", 
    "likedMost", "interestSource", "recommendation", "comments"
]

FIELD_LABELS = {
    "firstName": "First Name", 
    "lastName": "Last Name", 
    "streetAddress": "Street Address",
    "city": "City", 
    "state": "State", 
    "zip": "Zip Code", 
    "telephone": "Telephone Number",
    "email": "Email Address", 
    "dateOfSurvey": "Date of Survey (YYYY-MM-DD)", 
    "likedMost": "What you liked most (students, location, campus, atmosphere, dorms)",
    "interestSource": "How you heard about us (friends, television, internet, other)",
    "recommendation": "Recommendation likelihood (very likely, likely, unlikely)", 
    "comments": "Additional Comments"
}

# AI Brain Configuration - Using Gemini 3.1 Flash for high-speed reasoning.
llm = ChatGoogleGenerativeAI(model="gemini-3.1-flash-lite-preview", temperature=0, max_retries=1)

class IntentExtraction(BaseModel):
    """Structured output for the LLM to categorize the user's request."""
    intent: str = Field(description="create, read, delete, update, confirm, or cancel")
    details: dict = Field(default_factory=dict, description="Extracted properties (e.g. city: Fairfax).")
    target_id: Optional[int] = Field(None, description="The record ID if explicitly provided.")

#Graph nodes

def classify_intent_node(state: AgentState):
    """
    NODE: CLASSIFY INTENT
    Analyzes user input using LLM + Regex. 
    REINFORCED: Locks the user in 'Creation Mode' to prevent field intake from looping.
    FIXED: Keywords re-ordered to prioritize Delete/Update over general Read requests.
    FIXED: Added search-identity extraction to separate target name from change-data.
    """
    recent_messages = state["messages"][-3:]
    last_msg = recent_messages[-1].content
    last_msg_lower = last_msg.lower().strip()
    
    prev_intent = state.get("intent", "unknown")
    is_mid_creation = prev_intent == "create"
    is_mid_update = prev_intent == "update"
    
    # Calculate missing fields for multi-turn intake
    current_draft = state.get("draft_survey", {})
    missing = [f for f in REQUIRED_FIELDS if not current_draft.get(f)]
    is_draft_complete = len(missing) == 0
    
    # 1. IMMEDIATE HEURISTICS (Abort/Start/Confirm)
    if any(kw == last_msg_lower for kw in ["no", "cancel", "stop", "reset", "abort"]):
        return {"intent": "cancel", "draft_survey": {}, "confirmed": False, "target_id": None}

    if any(kw == last_msg_lower for kw in ["create", "create a survey", "new survey", "start"]):
        return {"intent": "create", "draft_survey": {}, "confirmed": False, "target_id": None}

    # Affirmation check for commit staging
    if any(kw in last_msg_lower for kw in ["yes", "save", "proceed", "ok", "yup", "do it"]):
        if is_mid_creation and is_draft_complete:
            return {"intent": "execute_create", "confirmed": True}
        if (prev_intent in ["delete", "update"]) and state.get("target_id"):
            exec_intent = "execute_delete" if prev_intent == "delete" else "execute_update"
            return {"intent": exec_intent, "confirmed": True}

    #LLM intent extraction
    prompt = (
        "Classify intent: create, read, delete, update, confirm, cancel. "
        "IMPORTANT: Map fields like 'first name' to 'firstName', 'last name' to 'lastName'. "
        "For updates: extract the requested changes into 'details'."
    )
    
    try:
        structured_llm = llm.with_structured_output(IntentExtraction)
        extraction = structured_llm.invoke([SystemMessage(content=prompt)] + recent_messages)
        final_intent = extraction.intent
        new_details = {k: v for k, v in extraction.details.items() if v and str(v).strip()}
        extracted_id = extraction.target_id
    except Exception:
        final_intent = prev_intent if is_mid_creation or is_mid_update else "unknown"
        new_details = {}
        extracted_id = None

  
    mapping = {
        "first name": "firstName", "firstname": "firstName", "last name": "lastName", "lastname": "lastName",
        "address": "streetAddress", "street address": "streetAddress", "zip": "zip", "zip code": "zip",
        "phone": "telephone", "telephone": "telephone", "date": "dateOfSurvey", "date of survey": "dateOfSurvey",
        "liked": "likedMost", "interest": "interestSource", "recommend": "recommendation", "comments": "comments",
        "city": "city", "state": "state"
    }
    
    cleaned_new_details = {}
    for label, key in mapping.items():
        pattern = rf"{label}(?:\s+(?:of|for|in|is|as)\s+(?:id|record|#)?\s*[a-zA-Z0-9\s]*)?\s+(?:to|is|as|should be|with)\s+([^.,?!]+)"
        match = re.search(pattern, last_msg_lower)
        if match: cleaned_new_details[key] = match.group(1).strip()

    # Combine Regex and LLM results
    for k, v in new_details.items():
        k_norm = k.lower().replace("_", " ")
        found_key = next((v_map for k_map, v_map in mapping.items() if k_map in k_norm), k)
        if found_key in REQUIRED_FIELDS: 
            if found_key not in cleaned_new_details: cleaned_new_details[found_key] = v

    if is_mid_creation and not cleaned_new_details:
        is_hard_command = any(kw in last_msg_lower for kw in ["show", "list", "delete", "remove", "count", "cancel"])
        if not is_hard_command and missing:
            cleaned_new_details[missing[0]] = last_msg

    # Parser
    lines = [line.strip() for line in last_msg.split('\n') if line.strip()]
    if is_mid_creation and len(lines) >= 5:
        final_intent = "create"
        for i, field in enumerate(REQUIRED_FIELDS):
            if i < len(lines): cleaned_new_details[field] = lines[i]

    current_target_id = state.get("target_id")
    
    #  Deletion/Update Keywords
    if any(kw in last_msg_lower for kw in ["delete", "remove", "erase"]):
        final_intent = "delete"
    elif any(kw in last_msg_lower for kw in ["update", "change", "modify", "edit"]):
        final_intent = "update"
    # Read/Search Keywords
    elif any(kw in last_msg_lower for kw in ["show", "list", "how many", "count", "find", "survey"]):
        final_intent = "read"
        # Reset state for fresh search
        id_match = re.search(r'(?:id|record|#)\s*(\d+)', last_msg_lower)
        if not id_match and not extracted_id:
            current_target_id = None
            current_draft = {}
        elif id_match:
            current_target_id = int(id_match.group(1))

    if final_intent in ["delete", "update"] and not is_mid_creation:
        target_match = re.search(r'(?:delete|remove|of|for|record|survey)\s+([a-zA-Z\s]+?)(?:\s+record|\s+survey|\s+to|\'s|$)', last_msg_lower)
        if target_match:
            target_name = target_match.group(1).strip()
            # Stop words to prevent record/survey from being treated as names
            if target_name not in ["record", "survey", "entry"]:
                parts = target_name.split()
                if len(parts) >= 1:
                    cleaned_new_details["_search_firstName"] = parts[0]
                    if len(parts) > 1: cleaned_new_details["_search_lastName"] = parts[1]

    if is_mid_creation and final_intent not in ["cancel", "delete", "update"]:
        final_intent = "create"
    if is_mid_update and final_intent not in ["cancel", "read", "delete", "confirm"]:
        final_intent = "update"

    return {
        "intent": final_intent if final_intent != "unknown" else prev_intent,
        "draft_survey": {**current_draft, **cleaned_new_details},
        "target_id": extracted_id or current_target_id,
        "confirmed": False
    }

def create_workflow_node(state: AgentState):
    """NODE: MULTI-TURN INTAKE (Creation logic)"""
    draft = state["draft_survey"]
    missing = [f for f in REQUIRED_FIELDS if not draft.get(f)]
    
    if not missing:
        rows = [f"• <b>{FIELD_LABELS.get(f, f).split(' (')[0]}</b>: {draft.get(f)}" for f in REQUIRED_FIELDS]
        summary = "\n".join(rows)
        return {"messages": [AIMessage(content=f"Review your entry:\n\n{summary}\n\nShall I save this to MySQL?")], "confirmed": False}
    
    next_field = missing[0]
    prompt = f"Got it. What is the **{FIELD_LABELS[next_field]}**?"
    if len(missing) == len(REQUIRED_FIELDS):
        prompt = f"I'll help you create a new student survey. To start, what is the student's **{FIELD_LABELS[next_field]}**?"
    
    return {"messages": [AIMessage(content=prompt)], "intent": "create"}

def tool_execution_node(state: AgentState):
    """
    NODE: TOOL EXECUTION (CRUD with AWS RDS)
    FIXED: Now uses specific search-keys (_search_firstName) to resolve IDs before performing updates/deletions.
    """
    intent = state["intent"]
    target_id = state.get("target_id")
    draft = state.get("draft_survey", {})
    last_msg = state["messages"][-1].content.lower()
    
    with Session(engine) as session:
        try:
            if intent == "cancel":
                return {"messages": [AIMessage(content="✅ Operation cancelled. Memory cleared.")], "intent": "completed", "target_id": None, "draft_survey": {}, "confirmed": False}

            # Search Logic
            if intent in ["delete", "update", "read"] and not target_id:
                # Use dedicated search keys first, fall back to general draft fields
                fname = draft.get("_search_firstName") or draft.get("firstName")
                lname = draft.get("_search_lastName") or draft.get("lastName")
                if fname or lname:
                    stmt = select(StudentSurvey)
                    if fname: stmt = stmt.where(StudentSurvey.firstName.like(f"%{fname}%"))
                    if lname: stmt = stmt.where(StudentSurvey.lastName.like(f"%{lname}%"))
                    record = session.exec(stmt).first()
                    if record: target_id = record.id
                    elif intent in ["delete", "update"]:
                        return {"messages": [AIMessage(content=f"🔍 Record for <b>{fname or ''} {lname or ''}</b> not found.")], "intent": "completed", "target_id": None, "draft_survey": {}, "confirmed": False}

            # delete safe policy
            if intent == "delete" and target_id:
                target = session.get(StudentSurvey, target_id)
                if target:
                    full_details = "\n".join([f"• <b>{FIELD_LABELS.get(k, k).split(' (')[0]}</b>: {v}" for k, v in target.model_dump().items() if k != 'id'])
                    return {"messages": [AIMessage(content=f"🗑️ Found survey for <b>#{target_id}</b>:\n\n{full_details}\n\n<b>Are you sure?</b> Type 'yes' to delete.")], "intent": "delete", "target_id": target_id}

            #Update state
            if intent == "update" and target_id:
                target = session.get(StudentSurvey, target_id)
                if target:
                    # Filter for real property changes (ignoring lookup/search tags)
                    changes = {k: v for k, v in draft.items() if hasattr(StudentSurvey, k) and k != 'id' and not k.startswith("_") and v.lower() != str(getattr(target, k)).lower()}
                    
                    if not changes: 
                        return {"messages": [AIMessage(content=f"I found Record #{target_id} ({target.firstName}). What field should I change?")], "intent": "update", "target_id": target_id}
                    
                    summary = "\n".join([f"• <b>{FIELD_LABELS.get(k, k).split(' (')[0]}</b> → {v}" for k, v in changes.items()])
                    return {"messages": [AIMessage(content=f"📝 Update for <b>#{target_id}</b> with these changes:\n\n{summary}\n\nProceed?")], "intent": "update", "target_id": target_id}
            #database write
            if intent == "execute_create":
                obj = StudentSurvey(**state['draft_survey'])
                session.add(obj); session.commit(); session.refresh(obj)
                return {"messages": [AIMessage(content=f"✅ Success! Record ID: <b>{obj.id}</b> saved.")], "intent": "completed", "draft_survey": {}, "target_id": None, "confirmed": False}

            if intent == "execute_delete" and target_id:
                target = session.get(StudentSurvey, target_id)
                if target:
                    session.delete(target); session.commit()
                    return {"messages": [AIMessage(content=f"🗑️ Record <b>#{target_id}</b> deleted.")], "intent": "completed", "draft_survey": {}, "target_id": None, "confirmed": False}

            if intent == "execute_update" and target_id:
                target = session.get(StudentSurvey, target_id)
                if target:
                    for k, v in draft.items():
                        if hasattr(target, k) and k != 'id' and not k.startswith("_"): setattr(target, k, v)
                    session.add(target); session.commit()
                    return {"messages": [AIMessage(content=f"✅ Record <b>#{target_id}</b> updated successfully.")], "intent": "completed", "draft_survey": {}, "target_id": None, "confirmed": False}

            
            if intent == "read" or any(kw in last_msg for kw in ["show", "list", "how many", "count"]):
                is_count = any(kw in last_msg for kw in ["how many", "count"])
                statement = select(StudentSurvey)
                if target_id:
                    statement = statement.where(StudentSurvey.id == target_id)
                else:
                    for field, value in draft.items():
                        if hasattr(StudentSurvey, field) and value and not field.startswith("_"):
                            statement = statement.where(getattr(StudentSurvey, field).like(f"%{value}%"))
                
                if is_count:
                    count_stmt = select(func.count()).select_from(statement.subquery())
                    total = session.exec(count_stmt).one()
                    return {"messages": [AIMessage(content=f"📊 I found <b>{total}</b> students matching your request.")], "intent": "completed", "draft_survey": {}, "target_id": None}
                
                res = session.exec(statement.order_by(StudentSurvey.id.desc()).limit(10)).all()
                if not res: return {"messages": [AIMessage(content="🔍 No matching survey records were found.")], "intent": "completed", "draft_survey": {}, "target_id": None}
                
                if len(res) == 1 or target_id:
                    r = res[0]
                    full_details = "\n".join([f"• <b>{FIELD_LABELS.get(k, k).split(' (')[0]}</b>: {v}" for k, v in r.model_dump().items() if k != 'id'])
                    return {"messages": [AIMessage(content=f"🔍 Record <b>#{r.id}</b> Details:\n\n{full_details}")], "intent": "completed", "draft_survey": {}, "target_id": None}
                
                rows = "\n".join([f"• ID <b>{r.id}</b>: {r.firstName} {r.lastName} ({r.city})" for r in res])
                return {"messages": [AIMessage(content=f"🔍 Results:\n\n{rows}")], "intent": "completed", "draft_survey": {}, "target_id": None}

        except Exception as e:
            return {"messages": [AIMessage(content=f"❌ Error: {str(e)}")], "intent": "completed", "draft_survey": {}, "target_id": None}
            
    return {"messages": [AIMessage(content="I'm ready for your next request.")], "intent": "completed", "draft_survey": {}, "target_id": None}

# Langgraph State machine

workflow = StateGraph(AgentState)
workflow.add_node("classify", classify_intent_node)
workflow.add_node("create_logic", create_workflow_node)
workflow.add_node("tools", tool_execution_node)
workflow.set_entry_point("classify")

def router(state):
    if state["intent"] == "cancel": return "tools"
    if state["intent"] == "create": return "create_logic"
    if state["intent"] in ["delete", "update", "read"] or "execute" in state["intent"]: return "tools"
    return "tools"

workflow.add_conditional_edges("classify", router)
workflow.add_conditional_edges("create_logic", lambda x: "tools" if x.get("intent") == "execute_create" else END)
workflow.add_edge("tools", END)
agent_app = workflow.compile()

# Fast api server

api = FastAPI()
api.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
sessions = {}

@api.post("/agent/query")
async def chat(request: dict):
    user_msg, sess_id = request.get("message", ""), request.get("session_id", "default")
    if sess_id not in sessions:
        sessions[sess_id] = {"messages": [], "draft_survey": {}, "intent": "unknown", "confirmed": False, "target_id": None}
    state = sessions[sess_id]
    state["messages"].append(HumanMessage(content=user_msg))
    try:
        updated = agent_app.invoke(state)
        #Synchronize session state with Graph output
        sessions[sess_id].update({
            "draft_survey": updated.get("draft_survey", {}),
            "intent": updated.get("intent", "unknown"),
            "confirmed": updated.get("confirmed", False),
            "target_id": updated.get("target_id", None)
        })
        final_response = updated["messages"][-1]
        sessions[sess_id]["messages"].append(final_response)
        return {"response": final_response.content}
    except Exception as e:
        return {"response": f"Error: {str(e)}"}

if __name__ == "__main__":
    try:
        SQLModel.metadata.create_all(engine)
    except Exception: pass
    uvicorn.run(api, host="0.0.0.0", port=8000)

# This file handles all direct communication with AWS RDS.
# All 4 CRUD tools (List, Create, Update, Delete) are preserved.

import os
import json
import logging
import sys
from typing import Optional, List
from sqlmodel import Field, SQLModel, create_engine, Session, select

try:
    from fastmcp import FastMCP
except ImportError:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        print("CRITICAL: fastmcp library not found. Ensure 'pip install fastmcp' is in your Dockerfile.")
        sys.exit(1)

# Setup logging so that we can see errors in 'kubectl logs'
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mcp-backend")

# DATABASE CONFIGURATION 
class StudentSurvey(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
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

# AWS RDS Connection 
RDS_URL = "mysql+pymysql://admin:Swesai%259702@swe-project-db.ctjzkt5fpkww.us-east-1.rds.amazonaws.com:3306/survey_db"
DB_URL = os.getenv("DATABASE_URL", RDS_URL)

# Connect timeout ensures the pod doesn't hang if RDS is unreachable
engine = create_engine(DB_URL, echo=False, connect_args={"connect_timeout": 10})

mcp = FastMCP("Student Survey Tool Server")

def ensure_db():
    """Initializes tables if they don't exist in RDS."""
    try:
        SQLModel.metadata.create_all(engine)
        logger.info("RDS Connection Successful and Tables Verified.")
    except Exception as e:
        logger.error(f"RDS Connection Check Failed: {e}")
        pass


@mcp.tool()
def list_surveys() -> str:
    """Lists the 10 most recent student surveys from RDS."""
    ensure_db()
    with Session(engine) as session:
        statement = select(StudentSurvey).order_by(StudentSurvey.id.desc()).limit(10)
        results = session.exec(statement).all()
        return json.dumps([r.model_dump() for r in results])

@mcp.tool()
def create_survey(data_json: str) -> str:
    """Creates a new student survey record in AWS RDS."""
    ensure_db()
    try:
        if isinstance(data_json, str):
            data = json.loads(data_json)
        else:
            data = data_json
        new_survey = StudentSurvey(**data)
        with Session(engine) as session:
            session.add(new_survey)
            session.commit()
            session.refresh(new_survey)
            return f"Successfully created survey in RDS with ID: {new_survey.id}"
    except Exception as e:
        return f"Database Error: {str(e)}"

@mcp.tool()
def update_survey(survey_id: int, updates_json: str) -> str:
    """Updates an existing record in RDS."""
    ensure_db()
    try:
        if isinstance(updates_json, str):
            updates = json.loads(updates_json)
        else:
            updates = updates_json
            
        with Session(engine) as session:
            db_entry = session.get(StudentSurvey, survey_id)
            if not db_entry: return f"Error: Record {survey_id} not found."
            for key, value in updates.items():
                if hasattr(db_entry, key):
                    setattr(db_entry, key, value)
            session.add(db_entry)
            session.commit()
            return f"Successfully updated record {survey_id} in RDS."
    except Exception as e:
        return f"Update Error: {str(e)}"

@mcp.tool()
def delete_survey(survey_id: int) -> str:
    """Deletes a record from AWS RDS."""
    ensure_db()
    with Session(engine) as session:
        db_entry = session.get(StudentSurvey, survey_id)
        if not db_entry: return f"Error: Record {survey_id} not found."
        session.delete(db_entry)
        session.commit()
        return f"Successfully deleted record {survey_id} from RDS."

if __name__ == "__main__":
    try:
        # Check DB connectivity once at startup
        ensure_db()
        
        logger.info("Starting MCP Backend on port 8001 (SSE Mode)...")
        # transport="sse" is REQUIRED for Kubernetes. 
        # This keeps the pod alive and listening for HTTP requests from the Agent.
        mcp.run(transport="sse", host="0.0.0.0", port=8001)
    except Exception as e:
        logger.error(f"CRITICAL ERROR DURING STARTUP: {e}")
        # Exit with code 1 so you can see the error in Rancher/kubectl logs
        sys.exit(1)
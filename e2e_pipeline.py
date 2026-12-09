
import os
import json
import re
import requests

from dotenv import load_dotenv
from openrouter import OpenRouter


# -----------------------------------
# STEP 1: Load environment variables
# -----------------------------------

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
SHEETDB_API_URL = os.getenv("SHEETDB_API_URL")

if not OPENROUTER_API_KEY:
    raise ValueError("OPENROUTER_API_KEY is missing from .env")

if not SHEETDB_API_URL:
    raise ValueError("SHEETDB_API_URL is missing from .env")


# -----------------------------------
# STEP 2: Initialize OpenRouter
# -----------------------------------

open_router = OpenRouter(
    api_key=OPENROUTER_API_KEY
)


# -----------------------------------
# STEP 3: Sample resume
# -----------------------------------

resume_text = """
Name: Avinash paul
Email: avinashpaul@gmail.com
Role: Software Engineer

Skills:
Python, Java, SQL
"""


# -----------------------------------
# STEP 4: Extract information using LLM
# -----------------------------------

def extract_candidate_details(raw_text):

    prompt = f"""
You are an enterprise resume extraction system.

Extract the following information from the resume:

1. Name
2. Email
3. Role
4. Skills

Return ONLY valid JSON.

Required JSON structure:

{{
    "Name": "candidate name",
    "Email": "candidate email",
    "Role": "candidate role",
    "Skills": ["skill1", "skill2"]
}}

Do not include Markdown or explanations.

Resume:
{raw_text}
"""

    try:

        response = open_router.chat.send(
            model='openrouter/free',
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0
        )

        raw_output = response.choices[0].message.content

        if not raw_output:
            raise ValueError("LLM returned an empty response.")

        print("\nLLM Raw Output:")
        print(raw_output)

        # Convert JSON string into Python dictionary
        candidate_data = json.loads(raw_output)

        if not isinstance(candidate_data, dict):
            raise ValueError("LLM output must be a JSON object.")

        return candidate_data

    except (ValueError, AttributeError, TypeError, KeyError) as error:
        print("LLM extraction or JSON error:", error)
        return None

    except Exception as error:
        print("OpenRouter API error:", error)
        return None


# -----------------------------------
# STEP 5: Validate extracted data
# -----------------------------------

def validate_candidate(data):

    required_fields = ["Name", "Email", "Role", "Skills"]

    for field in required_fields:

        if field not in data:
            print("Missing required field:", field)
            return False

    if not isinstance(data["Name"], str) or not data["Name"].strip():
        print("Invalid candidate name.")
        return False

    if not isinstance(data["Role"], str) or not data["Role"].strip():
        print("Invalid candidate role.")
        return False

    if not isinstance(data["Skills"], list):
        print("Skills must be a list.")
        return False

    if not all(isinstance(skill, str) for skill in data["Skills"]):
        print("Every skill must be a string.")
        return False

    email = str(data["Email"]).strip().lower()

    email_pattern = r'^[a-zA-Z0-9._%+-]+@gmail\.com$'

    if not re.fullmatch(email_pattern, email):
        print("Invalid Gmail address:", email)
        return False

    data["Email"] = email

    return True


# -----------------------------------
# STEP 6: Insert candidate into SheetDB
# -----------------------------------

def save_to_sheetdb(candidate):

    try:

        # Fetch existing Google Sheets records
        get_response = requests.get(
            SHEETDB_API_URL,
            timeout=10
        )

        get_response.raise_for_status()

        existing_data = get_response.json()

        if not isinstance(existing_data, list):
            raise ValueError("Unexpected SheetDB response format.")

        # Check duplicate email
        for item in existing_data:

            existing_email = str(
                item.get("Email", "")
            ).strip().lower()

            if existing_email == candidate["Email"]:

                print("\nDuplicate applicant found!")
                print("Candidate already exists in Google Sheets.")
                return False

        # Prepare SheetDB payload
        payload = {
            "data": [
                {
                    "Name": candidate["Name"].strip(),
                    "Email": candidate["Email"],
                    "Role": candidate["Role"].strip(),
                    "Skills": ", ".join(candidate["Skills"]),
                    "Status": "Verified"
                }
            ]
        }

        print("\nFinal SheetDB Payload:")
        print(json.dumps(payload, indent=4))

        # Insert record
        post_response = requests.post(
            SHEETDB_API_URL,
            json=payload,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json"
            },
            timeout=10
        )

        post_response.raise_for_status()

        print("\nHTTP Status:", post_response.status_code)
        print("SheetDB Response:", post_response.text)

        # Verify insertion
        verify_response = requests.get(
            SHEETDB_API_URL,
            timeout=10
        )

        verify_response.raise_for_status()

        updated_records = verify_response.json()

        for item in updated_records:

            stored_email = str(
                item.get("Email", "")
            ).strip().lower()

            if stored_email == candidate["Email"]:

                print("\nCandidate record found in Google Sheets.")

                print("Stored Name:", item.get("Name", ""))

                if item.get("Name", "").strip() == candidate["Name"].strip():
                    print("Name verification successful.")
                    return True

                print("Warning: Name was not stored correctly.")
                return False

        print("Candidate was not found during verification.")
        return False

    except requests.exceptions.Timeout:
        print("SheetDB request timed out.")

    except requests.exceptions.RequestException as error:
        print("SheetDB API error:", error)

    except (ValueError, TypeError, AttributeError) as error:
        print("Data processing error:", error)

    return False


# -----------------------------------
# STEP 7: Unified execution workflow
# -----------------------------------

def main():

    print("Starting LLM to SheetDB integration...")

    # Extract candidate details
    candidate = extract_candidate_details(resume_text)

    if candidate is None:
        print("Extraction failed. Stopping workflow.")
        return

    # Validate candidate details
    if not validate_candidate(candidate):
        print("Validation failed. Stopping workflow.")
        return

    print("\nValidated Candidate Details:")
    print(json.dumps(candidate, indent=4))

    # Save candidate information
    result = save_to_sheetdb(candidate)

    if result:
        print("\nWorkflow completed successfully.")

    else:
        print("\nWorkflow completed with insertion or verification issues.")


# -----------------------------------
# STEP 8: Program execution
# -----------------------------------

if __name__ == "__main__":
    main()

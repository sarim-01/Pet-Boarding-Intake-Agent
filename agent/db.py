"""Supabase client shared by all agent tools."""

import os

from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_SERVICE_KEY = os.environ["SUPABASE_SERVICE_KEY"]

db: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
import os
import sys
import logging
from datetime import datetime, timezone

# Add workspace to path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | %(message)s')
logger = logging.getLogger('ayusutra-migration')

try:
    from main import db, SYSTEM_COLLECTIONS, _normalize_doc
    print("✅ Successfully imported main.py and Firestore db client.")
except Exception as e:
    print(f"❌ Failed to import main.py: {e}")
    sys.exit(1)

def migrate():
    print("\n🚀 Starting AyuSutra Database Collection Migration Utility...")
    
    try:
        collections = list(db.collections())
        print(f"Found {len(collections)} total root collections in Firestore.")
    except Exception as e:
        print(f"❌ Failed to list collections: {e}")
        return

    migrated_consultations = 0
    migrated_results = 0
    deleted_collections = 0
    
    # SYSTEM_COLLECTIONS we skip
    skip_collections = set(SYSTEM_COLLECTIONS)
    skip_collections.add("login_attempts") # skip rate limits collection
    
    for coll_ref in collections:
        coll_name = coll_ref.id
        if coll_name in skip_collections:
            continue
            
        print(f"\nAnalyzing collection: '{coll_name}'...")
        docs = list(coll_ref.stream())
        
        if not docs:
            print(f"  Collection is empty. Skipping.")
            continue
            
        is_consultation = False
        is_assessment = False
        
        # Detect schema from the first document
        first_doc = docs[0].to_dict()
        if 'disease' in first_doc and 'age' in first_doc:
            is_consultation = True
            print("  -> Detected as consultation collection (patient name based)")
        elif 'assessment' in first_doc and 'contact' in first_doc:
            is_assessment = True
            print("  -> Detected as assessment results collection (contact detail based)")
        else:
            print("  -> Schema could not be auto-detected. Skipping to prevent data loss.")
            continue
            
        # Migrate documents
        for doc in docs:
            doc_data = doc.to_dict()
            doc_id = doc.id
            
            # Normalize dates
            doc_data = _normalize_doc(doc_data)
            
            if is_consultation:
                # Add to consultations flat collection
                db.collection('consultations').add(doc_data)
                migrated_consultations += 1
                print(f"    Migrated consultation: {doc_data.get('name', 'Unknown')} - {doc_data.get('disease')}")
            elif is_assessment:
                # Add to assessment_leads flat collection
                db.collection('assessment_leads').add(doc_data)
                migrated_results += 1
                print(f"    Migrated assessment lead: {doc_data.get('contact', 'Unknown')} - {doc_data.get('assessment')}")
                
            # Delete migrated document
            coll_ref.document(doc_id).delete()
            
        deleted_collections += 1
        print(f"  Cleaned up legacy root collection: '{coll_name}'")

    print("\n====================================================")
    print("MIGRATION COMPLETED SUCCESSFULLY")
    print("====================================================")
    print(f"  - Migrated consultations: {migrated_consultations}")
    print(f"  - Migrated assessment results: {migrated_results}")
    print(f"  - Cleaned up collections: {deleted_collections}")
    print("====================================================")

if __name__ == "__main__":
    confirm = input("⚠️ WARNING: This will merge all dynamic collections and delete them. Type 'YES' to proceed: ")
    if confirm.strip() == "YES":
        migrate()
    else:
        print("Migration cancelled.")

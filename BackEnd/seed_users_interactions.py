import csv
from pathlib import Path
from datetime import datetime
from sqlalchemy.exc import IntegrityError

# Use the app's configured database and models
from database import engine, SessionLocal
from models import Base, User, Interaction


def seed_users_from_csv() -> None:
    """Seed users from CSV file."""
    backend_dir = Path(__file__).resolve().parent
    project_root = backend_dir.parent
    csv_path = project_root / "supabase" / "migrations" / "users.csv"
    
    if not csv_path.exists():
        print(f"Users CSV file not found: {csv_path}")
        return
    
    db = SessionLocal()
    try:
        # Check if users already exist
        existing_users = db.query(User).count()
        if existing_users > 0:
            print(f"Users already seeded ({existing_users} rows). Skipping.")
            return
        
        print(f"Seeding users from {csv_path} ...")
        users_added = 0
        
        with open(csv_path, 'r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            for row in reader:
                try:
                    user = User(
                        id=int(row['id']),
                        username=row['nickname'],  # Use nickname as username
                        email=row['email'],
                        password_hash=row['hashed_password'],
                        created_at=datetime.fromisoformat(row['created_at'].replace('Z', '+00:00')) if row['created_at'] else datetime.utcnow(),
                        updated_at=datetime.fromisoformat(row['updated_at'].replace('Z', '+00:00')) if row['updated_at'] else datetime.utcnow()
                    )
                    db.add(user)
                    users_added += 1
                    
                    if users_added % 1000 == 0:
                        db.flush()
                        print(f"Processed {users_added} users...")
                        
                except (ValueError, IntegrityError) as e:
                    print(f"Skipping user {row.get('id', 'unknown')} (duplicate or invalid): {str(e)[:100]}...")
                    db.rollback()
                    continue
        
        db.commit()
        print(f"Successfully seeded {users_added} users.")
        
    except Exception as e:
        db.rollback()
        print(f"Error seeding users: {e}")
        raise
    finally:
        db.close()


def seed_interactions_from_csv() -> None:
    """Seed interactions from CSV file."""
    backend_dir = Path(__file__).resolve().parent
    project_root = backend_dir.parent
    csv_path = project_root / "supabase" / "migrations" / "interactions.csv"
    
    if not csv_path.exists():
        print(f"Interactions CSV file not found: {csv_path}")
        return
    
    db = SessionLocal()
    try:
        # Check if interactions already exist
        existing_interactions = db.query(Interaction).count()
        if existing_interactions > 0:
            print(f"Interactions already seeded ({existing_interactions} rows). Skipping.")
            return
        
        print(f"Seeding interactions from {csv_path} ...")
        interactions_added = 0
        
        with open(csv_path, 'r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            for row in reader:
                try:
                    interaction = Interaction(
                        id=int(row['id']),
                        user_id=int(row['user_id']),
                        movie_id=int(row['movie_id']),
                        action_type=row['action_type'],
                        value=float(row['value']) if row['value'] else None,
                        timestamp=datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00')) if row['timestamp'] else datetime.utcnow()
                    )
                    db.add(interaction)
                    interactions_added += 1
                    
                    if interactions_added % 5000 == 0:
                        db.flush()
                        print(f"Processed {interactions_added} interactions...")
                        
                except (ValueError, IntegrityError) as e:
                    print(f"Error adding interaction {row.get('id', 'unknown')}: {e}")
                    continue
        
        db.commit()
        print(f"Successfully seeded {interactions_added} interactions.")
        
    except Exception as e:
        db.rollback()
        print(f"Error seeding interactions: {e}")
        raise
    finally:
        db.close()


def seed_all_data() -> None:
    """Seed all data from CSV files."""
    print("Starting complete data seeding...")
    
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)
    
    # Seed in order: users first, then interactions
    seed_users_from_csv()
    seed_interactions_from_csv()
    
    print("Complete data seeding finished.")


if __name__ == "__main__":
    seed_all_data()
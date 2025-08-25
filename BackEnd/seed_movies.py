from pathlib import Path
from typing import Iterator, Tuple, Optional

# Use the app's configured database and models
from database import engine, SessionLocal
from models import Base, Movie


def _read_movies_dat(dat_path: Path) -> Iterator[Tuple[int, str, str, Optional[int]]]:
    """Stream-parse MovieLens 1M movies.dat without external deps.

    Each line format: movieId::Title (Year)::Genres
    """
    with dat_path.open("r", encoding="ISO-8859-1", errors="ignore") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split("::")
            if len(parts) < 3:
                continue
            try:
                movie_id = int(parts[0])
            except ValueError:
                continue
            title_raw = parts[1]
            title = title_raw
            # Extract year if present like "Toy Story (1995)"
            year = None
            if title_raw.endswith(")") and "(" in title_raw:
                try:
                    year_seg = title_raw[title_raw.rfind("(") + 1 : -1]
                    if len(year_seg) == 4 and year_seg.isdigit():
                        year = int(year_seg)
                        # Remove year from title
                        title = title_raw[:title_raw.rfind("(")].strip()
                except Exception:
                    year = None
            genres = parts[2]
            yield movie_id, title, genres, year


def seed_database() -> None:
    """Seed the database with movie data from MovieLens dataset."""
    # Ensure tables exist using the same Base/engine as the app
    Base.metadata.create_all(bind=engine)

    # Locate data directory at project root: <root>/data/movies.dat
    backend_dir = Path(__file__).resolve().parent
    project_root = backend_dir.parent
    data_path = project_root / "data" / "movies.dat"

    db = SessionLocal()
    try:
        # Quick idempotency check
        existing = db.query(Movie).count()
        if existing > 0:
            print(f"Movies already seeded ({existing} rows). Skipping.")
            return

        if not data_path.exists():
            raise FileNotFoundError(f"{data_path} not found")

        print(f"Seeding movies from {data_path} ...")
        num = 0
        for movie_id, title, genres, year in _read_movies_dat(data_path):
            db.add(
                Movie(
                    movie_id=movie_id,
                    title=title,
                    genres=genres,
                    release_year=year,
                    director=None,
                    cast_members=None,
                    plot_summary=None,
                    poster_url=None,
                    imdb_id=None,
                    tmdb_id=None,
                    vote_average=0.0,
                    vote_count=0,
                    popularity=0.0,
                    runtime=None,
                    language='en'
                )
            )
            num += 1
            if num % 1000 == 0:
                db.flush()
        db.commit()
        print(f"Successfully seeded {num} movies.")
    except Exception as e:
        db.rollback()
        print(f"An error occurred: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
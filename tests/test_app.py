import pytest
from app import app, db, Entry, User, validate_entry, validate_signup, bcrypt


#-- sets up the tests by disabling the in-built error catching, and uses a throwaway version of the database to prevent unnessecary clean-up
@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        db.create_all()
        with app.test_client() as client:
            yield client
            db.session.remove()
            db.drop_all()

#- Tests for Entry validation


#-tests that valid entries are added to the database
def test_validate_entry_valid():
    errors = validate_entry({
        "game_name": "TestEntry",
        "progress_text": "TestProgress",
        "priority":"4",

    })
    assert errors ==[]

#- tests entry with blank name is rejected
def test_validate_entry_missing_game_name():
    errors = validate_entry({
        "game_name": "",
        "progress_text": "testEntry2",
        "priority": "4",
    })
    assert "game_name is required" in errors


#- tests entry with blank description is rejected
def test_validate_entry_missing_progress_text():
    errors = validate_entry({
        "game_name": "Game",
        "progress_text": "",
        "priority": "3",
    })
    assert "progress/task text is required" in errors

#- tests entry with priority higher priority is rejected
def test_validate_entry_priority_out_of_range():
    errors = validate_entry({
        "game_name": "Game",
        "progress_text": "text",
        "priority": "9",
    })
    assert any("1 and 5" in e for e in errors)

#- tests entry with non-numeric priority is rejected
def test_validate_entry_non_integer_priority():
    
    errors = validate_entry({
        "game_name": "Game",
        "progress_text": "text",
        "priority": "abc",
    })
    assert any("integer" in e for e in errors)

#- tests for user sign-up/login


#- tests proper sign-up works
def test_validate_signup_valid():
    errors = validate_signup("a@b.com", "abc12345!", "abc12345!")
    assert errors == []

#- tests invalid email is rejected
def test_validate_signup_bad_email():
    errors = validate_signup("notanemail", "abc12345!", "abc12345!")
    assert any("email" in e.lower() for e in errors)

#- tests short password fails
def test_validate_signup_short_password():
    errors = validate_signup("a@b.com", "abc1!", "abc1!")
    assert any("8 characters" in e for e in errors)

#- tests password with no numbers fails
def test_validate_signup_no_number():
    errors = validate_signup("a@b.com", "abcdefg!", "abcdefg!")
    assert any("number" in e for e in errors)

#- tests password with no special character fails
def test_validate_signup_no_special_char():
    errors = validate_signup("a@b.com", "abc12345", "abc12345")
    assert any("special character" in e for e in errors)

#- tests that password/confirm passwrd not matching fails
def test_validate_signup_mismatch():
    errors = validate_signup("a@b.com", "abc12345!", "different!")
    assert any("do not match" in e for e in errors)


#- tests for the API flow of the website


#-tests that an unauthenticated user cant access the entries page
def test_api_entries_unauthenticated_returns_401(client):
    r = client.get("/api/entries")
    assert r.status_code == 401


#- tests that a sign-up users password is hashed using bcrypt
def test_signup_creates_user_with_bcrypt_hash(client):
    r = client.post("/signup", data={
        "email": "test@example.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    }, follow_redirects=False)   # don't follow the post-signup redirect
    assert r.status_code in (302, 303)
    user = User.query.filter_by(email="test@example.com").first()
    assert user is not None
    assert user.password_hash.startswith("$2b$")
#- tests that incorrect password returns a 401
def test_login_wrong_password_returns_401(client):
    client.post("/signup", data={
        "email": "test@example.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    client.get("/logout")   # clear the session that signup created
    r = client.post("/login", data={
        "email": "test@example.com",
        "password": "wrongpassword",
    })
    assert r.status_code == 401
#- tests that succesful login re-routes to entries page
def test_login_success_redirects(client):
    client.post("/signup", data={
        "email": "test@example.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    client.get("/logout")
    r = client.post("/login", data={
        "email": "test@example.com",
        "password": "abc12345!",
    }, follow_redirects=False)
    assert r.status_code in (302, 303)
#- tests full creation of a new task by a signed-in user
def test_create_entry_and_fetch_via_api(client):
    client.post("/signup", data={
        "email": "api@test.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    r = client.post("/api/entries", json={
        "game_name": "test",
        "progress_text": "test",
        "priority": 4,
    })
    assert r.status_code == 201
    data = r.get_json()
    assert data["game_name"] == "test"
    r2 = client.get("/api/entries")
    assert r2.status_code == 200
    assert len(r2.get_json()) == 1
#- tests the user can create and edit a entry
def test_edit_entry_updates_database(client):
    """POST to /entries/<id> with valid data updates the entry in the DB."""
    # Signup (auto-logs in) and create an entry
    client.post("/signup", data={
        "email": "edit@test.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    r = client.post("/api/entries", json={
        "game_name": "test",
        "progress_text": "test text",
        "priority": 2,
    })
    entry_id = r.get_json()["id"]

    # Edit via the HTML form route
    r = client.post(f"/entries/{entry_id}", data={
        "game_name": "Updated test",
        "progress_text": "Updated test text",
        "priority": "5",
    }, follow_redirects=False)
    assert r.status_code in (302, 303)

    # Confirm the DB row changed
    entry = db.session.get(Entry, entry_id)
    assert entry.game_name == "Updated test"
    assert entry.progress_text == "Updated test text"
    assert entry.priority == 5
#- tests the user can create and delete/finish an entry
def test_finish_entry_deletes_from_database(client):
    
    client.post("/signup", data={
        "email": "delete@test.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    r = client.post("/api/entries", json={
        "game_name": "delete test",
        "progress_text": "test text",
        "priority": 3,
    })
    entry_id = r.get_json()["id"]

    r = client.post(f"/entries/{entry_id}/finish", follow_redirects=False)
    assert r.status_code in (302, 303)

    # Row is gone
    assert db.session.get(Entry, entry_id) is None

#- tests that users can only see their own entries
def test_user2_sees_no_entries_from_user1(client):
    # User 1 signs up and creates one entry
    client.post("/signup", data={
        "email": "user1@test.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    client.post("/api/entries", json={
        "game_name": "test",
        "progress_text": "test text",
        "priority": 3,
    })
    assert len(client.get("/api/entries").get_json()) == 1
    client.get("/logout")

    # User 2 signs up — their list should be empty
    client.post("/signup", data={
        "email": "user2@test.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    r = client.get("/api/entries")
    assert r.status_code == 200
    assert r.get_json() == []          

#- tests that users cant delete another users entry by id
def test_user_cannot_edit_another_users_entry(client):
    
    # User 1 signs up and creates an entry
    client.post("/signup", data={
        "email": "user1@test.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    r = client.post("/api/entries", json={
        "game_name": "test",
        "progress_text": "test text",
        "priority": 3,
    })
    entry_id = r.get_json()["id"]
    client.get("/logout")

    # User 2 signs up and tries to access user 1's entry
    client.post("/signup", data={
        "email": "user2@test.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    # Edit route should 404
    assert client.get(f"/entries/{entry_id}", follow_redirects=False).status_code == 404
    # Delete route should 404
    assert client.post(f"/entries/{entry_id}/finish", follow_redirects=False).status_code == 404
    # And the entry still exists (user 1's data wasn't deleted)
    assert db.session.get(Entry, entry_id) is not None


#- tests that a user can log-out and session is cleared
def test_logout_clears_session(client):
    client.post("/signup", data={
        "email": "logout@test.com",
        "password": "abc12345!",
        "confirm_password": "abc12345!",
    })
    # Sanity: authenticated before logout
    assert client.get("/api/entries").status_code == 200

    r = client.get("/logout", follow_redirects=False)
    assert r.status_code in (302, 303)

    # Session is gone — API now refuses
    assert client.get("/api/entries").status_code == 401
    # And the /entries page redirects to login
    r = client.get("/entries", follow_redirects=False)
    assert r.status_code in (302, 303)

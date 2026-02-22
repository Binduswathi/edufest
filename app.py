import sqlite3
import os
from flask import Flask, jsonify, g, request, render_template

app = Flask(__name__)
DATABASE = 'event_portal_raw.db'


@app.route("/")
def landing_page():
    return render_template('mini.html')

def get_db():
    """Connects to the specific database and sets row factory for dictionary-like access."""
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row 
    return db

@app.teardown_appcontext
def close_connection(exception):
    """Closes the database connection at the end of the request."""
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def init_db(seed=True):
    """
    Creates the database schema and seeds default data ONLY if the DATABASE file
    does not already exist.
    """
    db_exists = os.path.exists(DATABASE)
    
    if db_exists:
        print(f"Database file '{DATABASE}' already exists. Skipping creation and seeding.")
        return

    print(f"Database file '{DATABASE}' not found. Creating schema and seeding data...")
    
    db = get_db()
    cursor = db.cursor()

    schema_sql = """
    CREATE TABLE Department (
        Id INTEGER PRIMARY KEY,
        Name TEXT NOT NULL
    );
    CREATE TABLE Category (
        Id INTEGER PRIMARY KEY,
        Name TEXT NOT NULL
    );
    CREATE TABLE Student (
        Id INTEGER PRIMARY KEY,
        RegNo TEXT NOT NULL,
        Password TEXT NOT NULL,
        DeptId INTEGER,
        FOREIGN KEY (DeptId) REFERENCES Department(Id)
    );
    CREATE TABLE Event (
        Id INTEGER PRIMARY KEY,
        Name TEXT NOT NULL,
        Club TEXT,
        Date TEXT NOT NULL,
        Time TEXT,
        Prize TEXT,
        Difficulty TEXT,
        Rules TEXT,
        Contact TEXT,
        RegistrationFee TEXT,
        DeptId INTEGER NOT NULL,
        CategoryId INTEGER NOT NULL,
        FOREIGN KEY (DeptId) REFERENCES Department(Id),
        FOREIGN KEY (CategoryId) REFERENCES Category(Id)
    );
    CREATE TABLE EventResult (
        Id INTEGER PRIMARY KEY,
        EventId INTEGER NOT NULL,
        TotalParticipants TEXT NOT NULL,
        Organiser TEXT,
        Highlights TEXT,
        Status TEXT,
        FOREIGN KEY (EventId) REFERENCES Event(Id)
    );
    CREATE TABLE Winners (
        Id INTEGER PRIMARY KEY,
        Prize TEXT,
        Position TEXT,
        EventId INTEGER NOT NULL,
        StudentRegNo TEXT NOT NULL,
        Department TEXT NOT NULL,
        Name TEXT NOT NULL,
        FOREIGN KEY (EventId) REFERENCES Event(Id)
    );
    CREATE TABLE Registration (
        Id INTEGER PRIMARY KEY,
        StudentName TEXT NOT NULL,
        StudentRegNo TEXT NOT NULL,
        Phone TEXT,
        RegistrationDate TEXT NOT NULL,
        Status TEXT NOT NULL,
        eventName TEXT NOT NULL,
        department Text 
    );
    """
    cursor.executescript(schema_sql)
    db.commit()
    print("Database schema created.")

    if seed:
        DEPT_NAMES = ['mca', 'cse', 'ece', 'ee', 'ce', 'me', 'mba', 'bba']
        CAT_NAMES = ['TECHNICAL', 'Sports', 'CULTURAL', 'Others']

        for name in DEPT_NAMES:
            cursor.execute("INSERT INTO Department (Name) VALUES (?)", (name,))
            print("department name added")
        
        for name in CAT_NAMES:
            cursor.execute("INSERT INTO Category (Name) VALUES (?)", (name,))
        db.commit()
        
        DEPT_MAP = {row[1]: row[0] for row in cursor.execute("SELECT Id, Name FROM Department").fetchall()}
        CAT_MAP = {row[1]: row[0] for row in cursor.execute("SELECT Id, Name FROM Category").fetchall()}
        
        

def get_id_by_name(table_name, name):
    """Fetches the Id from a table given its Name (case-insensitive search)."""
    db = get_db()
    cursor = db.cursor()
    
    sql = f"SELECT Id FROM {table_name} WHERE Name = ? COLLATE NOCASE"
    
    cursor.execute(sql, (name,))
    row = cursor.fetchone()
    return row['Id'] if row else None


@app.route('/department/events', methods=['GET'])
def get_nested_events():
    """Retrieves all events nested by Department -> Category."""
    db = get_db()
    cursor = db.cursor()

    sql_query = """
    SELECT 
        E.Id, D.Name AS DepartmentName, C.Name AS CategoryName, E.Name, E.Club, E.Date, E.Time, E.Prize, 
        E.Difficulty, E.Rules, E.Contact, E.RegistrationFee
    FROM Event E
    JOIN Department D ON E.DeptId = D.Id
    JOIN Category C ON E.CategoryId = C.Id
    ORDER BY D.Name, C.Name, E.Date;
    """
    
    cursor.execute(sql_query)
    flat_events = cursor.fetchall() 
    nested_data = {}

    for row in flat_events:
        event = dict(row) 
        dept_key = event['DepartmentName']
        category_key = event['CategoryName'].lower() 
        
        if dept_key not in nested_data: nested_data[dept_key] = {}
        if category_key not in nested_data[dept_key]: nested_data[dept_key][category_key] = []

        event_details = {
            'id': event['Id'], 'name': event['Name'], 'club': event['Club'], 'date': event['Date'], 
            'time': event['Time'], 'prize': event['Prize'], 'difficulty': event['Difficulty'], 
            'rules': event['Rules'], 'contact': event['Contact'], 'registrationFee': event['RegistrationFee'],

        }
        nested_data[dept_key][category_key].append(event_details)

    return jsonify(nested_data)

@app.route('/api/event/add', methods=['POST'])
def add_new_event():
    """
    Handles adding a new event, converting all text fields to lowercase
    for insertion to maintain consistency.
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No JSON data provided"}), 400

    required_fields = ['name', 'date', 'contact', 'department', 'category']
    if not all(field in data for field in required_fields):
        return jsonify({"error": "Missing required fields (name, date, contact, department, category)"}), 400

    department_name = data['department']
    category_name = data['category']
    
    try:
        dept_id = get_id_by_name('Department', department_name)
        category_id = get_id_by_name('Category', category_name)

        if dept_id is None:
            return jsonify({"error": f"Department '{department_name}' not found."}), 404
        if category_id is None:
            return jsonify({"error": f"Category '{category_name}' not found."}), 404

        db = get_db()
        cursor = db.cursor()

        sql = """
        INSERT INTO Event (
            Name, Club, Date, Time, Prize, Difficulty, Rules, Contact, RegistrationFee, DeptId, CategoryId
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        def safe_lower(value):
            if isinstance(value, str):
                return value.lower()
            return value

        params = (
            safe_lower(data['name']),            
            safe_lower(data.get('club')), 
            safe_lower(data['date']),            
            safe_lower(data.get('time')), 
            safe_lower(data.get('prize')), 
            safe_lower(data.get('difficulty')), 
            safe_lower(data.get('rules')), 
            safe_lower(data['contact']),         
            safe_lower(data.get('registrationFee')), 
            dept_id,                             
            category_id                          
        )

        cursor.execute(sql, params)
        db.commit()
        new_id = cursor.lastrowid
        
        return jsonify({
            "message": "Event added successfully!", 
            "eventId": new_id,
            "deptId": dept_id,
            "categoryId": category_id
        }), 201

    except sqlite3.Error as e:
        return jsonify({"error": "Database error during event insertion", "details": str(e)}), 500
    except Exception as e:
        return jsonify({"error": "An unexpected server error occurred", "details": str(e)}), 500

@app.route('/delete/event', methods=['DELETE'])
def delete_event():
    try:
        data = request.get_json()
        event_id = data.get('eventId') 
        
        if isinstance(event_id, dict) and 'eventId' in event_id:
            event_id = event_id['eventId']

        if not isinstance(event_id, int):
            return jsonify({"error": "Invalid or missing 'eventId' in request."}), 400

    except Exception:
        return jsonify({"error": "Could not parse request body."}), 400
        
    db = get_db()
    cursor = db.cursor()

    try:
        cursor.execute("SELECT Name FROM Event WHERE Id = ?", (event_id,))
        event_name = cursor.fetchone()
        
        if event_name:
             event_name = event_name['Name']
             cursor.execute("DELETE FROM Registration WHERE eventName = ? COLLATE NOCASE", (event_name,))
        
        cursor.execute("DELETE FROM Winners WHERE EventId = ?", (event_id,))
        cursor.execute("DELETE FROM EventResult WHERE EventId = ?", (event_id,))
        
        cursor.execute("DELETE FROM Event WHERE Id = ?", (event_id,))
        
        if cursor.rowcount == 0:
            db.rollback() 
            return jsonify({"error": f"Event with ID {event_id} not found."}), 404

        db.commit()
        
        return jsonify({
            "message": f"Event ID {event_id} and all related data deleted successfully.",
            "deleted_id": event_id
        }), 200

    except sqlite3.Error as e:
        db.rollback()
        return jsonify({"error": "Database error during deletion", "details": str(e)}), 500

@app.route('/register/add', methods=['POST'])
def registration():
    data = request.get_json()
    
    if not data:
        return jsonify({"error": "No JSON data provided for registration."}), 400

    required_fields = ['eventName', 'studentName', 'studentId', 'phone', 'department', 'registrationDate', 'status']
    
    # 1. Input Validation
    if not all(field in data for field in required_fields):
        missing = [field for field in required_fields if field not in data]
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    db = get_db()
    cursor = db.cursor()

    try:
        
        params = (
            data['studentName'].lower(),
            data['studentId'].upper(),      
            data['phone'],
            data['registrationDate'],
            data['status'].lower(),
            data['eventName'].lower(),
            data['department'].upper(),    
        )

        sql = """
        INSERT INTO Registration (
            StudentName, StudentRegNo, Phone, RegistrationDate, Status, eventName, department
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        
        cursor.execute(sql, params)
        db.commit()
        new_id = cursor.lastrowid
        
        return jsonify({
            "message": "Registration successful!", 
            "registrationId": new_id,
            "eventName": data['eventName'],
            "studentId": data['studentId']
        }), 201

    except sqlite3.IntegrityError as e:
        return jsonify({"error": "Database integrity error during registration.", "details": str(e)}), 409
    except Exception as e:
        return jsonify({"error": "An unexpected server error occurred during registration.", "details": str(e)}), 500

@app.route('/get/registrations', methods=['GET'])
def get_all_registrations():
    db = get_db()
    cursor = db.cursor()

    sql_query = """
    SELECT 
        Id, StudentName, StudentRegNo, Phone, RegistrationDate, Status, eventName, department
    FROM Registration;
    """
    
    try:
        cursor.execute(sql_query)
        registrations = cursor.fetchall() 
        
        registration_list = [dict(row) for row in registrations]

        return jsonify(registration_list), 200

    except sqlite3.Error as e:
        return jsonify({"error": "Database error while fetching registrations", "details": str(e)}), 500

@app.route('/api/departments', methods=['GET'])
def get_all_departments():
    """Retrieves all records from the Department table."""
    db = get_db()
    cursor = db.cursor()

    sql_query = "SELECT Id, Name FROM Department ORDER BY Name;"
    
    try:
        cursor.execute(sql_query)
        departments = cursor.fetchall() 
        
        department_list = [dict(row) for row in departments]

        return jsonify(department_list), 200

    except sqlite3.Error as e:
        print(f"Database error during department retrieval: {e}")
        return jsonify({"error": "Database error while fetching departments", "details": str(e)}), 500

@app.route('/eventResults/add', methods=['POST'])
def add_event_results():
    data = request.get_json()
    
    if not data:
        return jsonify({"error": "No JSON data provided."}), 400

    required_fields = ['eventId', 'totalParticipants', 'highlights']
    if not all(field in data for field in required_fields):
        missing = [field for field in required_fields if field not in data]
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400
    
    try:
        event_id = int(data['eventId'])
        
        total_participants = str(int(data['totalParticipants'])) 
    except (ValueError, TypeError):
        return jsonify({"error": "eventId and totalParticipants must be valid numbers."}), 400

    db = get_db()
    cursor = db.cursor()

    try:
        cursor.execute("SELECT Id FROM EventResult WHERE EventId = ?", (event_id,))
        if cursor.fetchone():
            return jsonify({"error": f"Event result for Event ID {event_id} already exists."}), 409

        params = (
            event_id,                                    
            total_participants,                          
            data.get('Organiser', '').lower(),           
            data.get('highlights', '').lower(),          
            data.get('status', 'completed').lower(),    
        )

        sql = """
        INSERT INTO EventResult (
            EventId, TotalParticipants, Organiser, Highlights, Status
        ) VALUES (?, ?, ?, ?, ?)
        """
        
        cursor.execute(sql, params)
        db.commit()
        new_id = cursor.lastrowid
        
        return jsonify({
            "message": "Event results added successfully!", 
            "resultId": new_id,
            "eventId": event_id
        }), 201

    except sqlite3.Error as e:
        db.rollback()
        return jsonify({"error": "Database error during event result insertion", "details": str(e)}), 500
    except Exception as e:
        return jsonify({"error": "An unexpected server error occurred", "details": str(e)}), 500

@app.route('/winner/add', methods=['POST'])
def add_winners():
    data = request.get_json()
    
    if not data:
        return jsonify({"error": "No JSON data provided."}), 400

    required_fields = ['eventId', 'studentId', 'department', 'name']
    if not all(field in data for field in required_fields):
        missing = [field for field in required_fields if field not in data]
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400
    
    try:
        event_id = int(data['eventId'])
    except (ValueError, TypeError):
        return jsonify({"error": "eventId must be a valid integer."}), 400

    db = get_db()
    cursor = db.cursor()

    try:
        params = (
            data.get('prize', '').lower(),            
            data.get('position', '').lower(),          
            event_id,                                 
            data.get('studentId', '').upper().strip(), 
            data.get('department', '').lower().strip(),
            data.get('name', '').lower().strip(),      
        )

        sql = """
        INSERT INTO Winners (
            Prize, Position, EventId, StudentRegNo, Department, Name
        ) VALUES (?, ?, ?, ?, ?, ?)
        """
        
        cursor.execute(sql, params)
        db.commit()
        new_id = cursor.lastrowid
        
        return jsonify({
            "message": "Winner added successfully!", 
            "winnerId": new_id,
            "eventId": event_id
        }), 201

    except sqlite3.IntegrityError as e:
        db.rollback()
        return jsonify({"error": "Database integrity error (Check EventId/NOT NULL fields)", "details": str(e)}), 409
    except Exception as e:
        return jsonify({"error": "An unexpected server error occurred", "details": str(e)}), 500

@app.route('/api/event_results', methods=['GET'])
def get_nested_event_results():
    """
    Retrieves and aggregates event, result, and winner data 
    into the nested 'eventResults' JavaScript structure: Department -> [Events].
    """
    db = get_db()
    cursor = db.cursor()
    final_data = {}
    
    try:
        # 1. FIX: Added E.Club to the SELECT statement
        base_query = """
        SELECT 
            E.Id, E.Name AS eventName, E.Club, D.Name AS department, C.Name AS category, 
            E.Date, ER.TotalParticipants, ER.Organiser AS organizer, ER.Highlights, ER.Status
        FROM Event E
        JOIN Department D ON E.DeptId = D.Id
        JOIN Category C ON E.CategoryId = C.Id
        JOIN EventResult ER ON E.Id = ER.EventId 
        ORDER BY D.Name, E.Date;
        """
        cursor.execute(base_query)
        base_events = cursor.fetchall() 
        
        # ... (winners_query and winners_by_event aggregation code is correct) ...

        winners_query = """
        SELECT 
            EventId, Position, Name, StudentRegNo AS studentId, Prize, Department
        FROM Winners
        ORDER BY EventId, Position;
        """
        cursor.execute(winners_query)
        winners_rows = cursor.fetchall()
        
        winners_by_event = {}
        for row in winners_rows:
            event_id = row['EventId']
            if event_id not in winners_by_event:
                winners_by_event[event_id] = []
            
            winners_by_event[event_id].append({
                'position': row['Position'],
                'name': row['Name'],
                'studentId': row['studentId'],
                'prize': row['Prize'],
                'department': row['Department'],
            })
            
        for row in base_events:
            event = dict(row) 
            
            dept_key = event['department'] 
            event_id = event['Id']
            
            # FIX: Safely convert TotalParticipants to an integer. 
            # Use '0' as a default if the value is None or an empty string.
            try:
                total_participants = int(event['TotalParticipants'] or '0')
            except ValueError:
                total_participants = 0 # Fallback if data is corrupted (e.g., 'abc')
            
            # FIX: Safely determine the organizer. The OR logic is safe now that E.Club is selected.
            organizer_name = event['organizer'] or event['Club'] 
            
            result_obj = {
                'id': event_id,
                'eventName': event['eventName'],
                'category': event['category'].lower(),
                'date': event['Date'],
                'status': event['Status'].lower(),
                'totalParticipants': total_participants, 
                
                'winners': winners_by_event.get(event_id, []),
                
                'highlights': event['Highlights'],
                'organizer': organizer_name,
            }
            
            if dept_key not in final_data:
                final_data[dept_key] = []
            
            final_data[dept_key].append(result_obj)

        return jsonify(final_data), 200

    except sqlite3.Error as e:
        print(f"Database error during event results retrieval: {e}")
        return jsonify({"error": "Database error while fetching event results", "details": str(e)}), 500
    except Exception as e:
        # Note: This is the fallback catch, but we've mitigated the most likely errors above.
        print(f"Unexpected error during event results aggregation: {e}")
        return jsonify({"error": "An unexpected server error occurred", "details": str(e)}), 500

# Assuming your get_id_by_name function is defined elsewhere in your file:
# def get_id_by_name(table_name, name):
#     # ... (your implementation) ...

@app.route('/event/edit/<int:event_id>', methods=['PUT'])
def edit_event(event_id):
    data = request.get_json()

    if not data:
        return jsonify({"error": "No JSON data provided for event update."}), 400

    db = get_db()
    cursor = db.cursor()
    
    # Required fields for a valid event record. 
    required_fields = ['name', 'date', 'department', 'category']
    if not all(field in data for field in required_fields):
        missing = [field for field in required_fields if field not in data]
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400
    
    try:
        # --- 1. Lookup IDs using the helper function ---
        
        # Look up DeptId (case-insensitive)
        dept_id = get_id_by_name('Department', data['department'].strip())
        if dept_id is None:
            return jsonify({"error": f"Invalid Department name: {data['department']}"}), 400

        # Look up CategoryId (case-insensitive)
        category_id = get_id_by_name('Category', data['category'].strip())
        if category_id is None:
            return jsonify({"error": f"Invalid Category name: {data['category']}"}), 400
        
        # --- 2. Check if the event exists ---
        cursor.execute("SELECT Id FROM Event WHERE Id = ?", (event_id,))
        if cursor.fetchone() is None:
            return jsonify({"error": f"Event with ID {event_id} not found."}), 404

        # --- 3. Execute Update ---
        sql = """
        UPDATE Event
        SET 
            Name = ?,
            Club = ?,
            Date = ?,
            Time = ?,
            Prize = ?,
            Difficulty = ?,
            Rules = ?,
            Contact = ?,
            RegistrationFee = ?,
            DeptId = ?,
            CategoryId = ?
        WHERE Id = ?
        """
        
        # Prepare parameters, defaulting to empty string if a non-required field is missing
        params = (
            data['name'].strip(),
            data.get('club', '').strip(),
            data['date'].strip(),
            data.get('time', '').strip(),
            data.get('prize', '').strip(),
            data.get('difficulty', '').strip(),
            data.get('rules', '').strip(),
            data.get('contact', '').strip(),
            data.get('registrationFee', '').strip(),
            dept_id,             # Use the looked-up integer ID
            category_id,         # Use the looked-up integer ID
            event_id
        )

        cursor.execute(sql, params)
        db.commit()

        return jsonify({
            "message": f"Event ID {event_id} updated successfully.",
            "updated_id": event_id
        }), 200

    except sqlite3.Error as e:
        db.rollback()
        print(f"Database error during event update: {e}")
        return jsonify({"error": "Database error during event update.", "details": str(e)}), 500
    except Exception as e:
        print(f"Unexpected server error: {e}")
        return jsonify({"error": "An unexpected server error occurred.", "details": str(e)}), 500
@app.route('/eventResults/edit', methods=['PUT'])
def edit_event_and_winners():
    data = request.get_json()

    if not data:
        return jsonify({"error": "No JSON data provided for result update."}), 400

    db = get_db()
    cursor = db.cursor()

    # Required fields for EventResult update
    required_results = ['totalParticipants', 'highlights', 'status']
    if not all(field in data for field in required_results):
        return jsonify({"error": "Missing required fields for EventResult (totalParticipants, highlights, status)."}), 400
    
    # Winners are expected as a list under the 'winners' key
    winners_list = data.get('winners', [])
    event_name = data['eventName']
    
    try:
        # --- 1. Check if EventResult exists ---
        cursor.execute("SELECT Id FROM EventResult er inner join Event e on er.EventId = e.Id where e.Name = ", (event_name,))
        if cursor.fetchone() is None:
            return jsonify({"error": f"EventResult for Event ID {event_id} not found. Use POST /eventResults/add to create it."}), 404

        # --- 2. Update EventResult Table ---
        sql_update_result = """
        UPDATE EventResult
        SET 
            TotalParticipants = ?,
            Organiser = ?,
            Highlights = ?,
            Status = ?
        WHERE EventId = ?
        """
        
        # Safely convert TotalParticipants to string
        params_result = (
            str(data['totalParticipants']).strip(),
            data.get('organiser', '').lower(),  # Use 'organiser' key as per client data
            data['highlights'].lower().strip(),
            data['status'].lower().strip(),
            event_id
        )

        cursor.execute(sql_update_result, params_result)

        # --- 3. Delete existing Winners for this EventId ---
        cursor.execute("DELETE FROM Winners WHERE EventId = ?", (event_id,))

        # --- 4. Insert New/Updated Winners ---
        if winners_list:
            sql_insert_winner = """
            INSERT INTO Winners (
                Prize, Position, EventId, StudentRegNo, Department, Name
            ) VALUES (?, ?, ?, ?, ?, ?)
            """
            winner_params = []
            
            for winner in winners_list:
                # Only insert if StudentRegNo is provided
                if winner.get('studentId', '').strip():
                    winner_params.append((
                        winner.get('prize', '').lower(),
                        winner.get('position', '').lower(),
                        event_id,
                        winner.get('studentId', '').upper().strip(),
                        winner.get('department', '').lower().strip(),
                        winner.get('name', '').lower().strip(),
                    ))
            
            # Execute batch insert
            if winner_params:
                cursor.executemany(sql_insert_winner, winner_params)

        # --- 5. Commit Transaction ---
        db.commit()

        return jsonify({
            "message": f"EventResult and Winners for Event ID {event_id} updated successfully.",
            "updated_event_id": event_id
        }), 200

    except sqlite3.Error as e:
        db.rollback()
        print(f"Database error during edit: {e}")
        return jsonify({"error": "Database error during event result edit.", "details": str(e)}), 500
    except Exception as e:
        db.rollback()
        print(f"Unexpected error during edit: {e}")
        return jsonify({"error": "An unexpected server error occurred during edit.", "details": str(e)}), 500


if __name__ == '__main__':
    with app.app_context():
        init_db(seed=True)
        
    app.run(debug=True)
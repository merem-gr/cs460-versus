######################################
# VERSUS skeleton app.py
# CS460 Final Project
######################################
# Covers the core: register/login, create bracket, browse, view.
# Students extend with: predictions, voting, round-closing (stored
# procedure), triggers, leaderboard (window functions), recursive CTE,
# follows, comments, indexes.
###################################################

import flask
from flask import Flask, request, render_template, redirect, url_for
import mysql.connector
import flask_login
import datetime
from werkzeug.security import generate_password_hash, check_password_hash  # added for hashing

app = Flask(__name__)
app.secret_key = 'super secret string'  # Change this!

# These will need to be changed according to your credentials.
DB_USER     = 'root'
DB_PASSWORD = 'fosc2000'
DB_NAME     = 'versus'
DB_HOST     = 'localhost'

def get_conn():
	return mysql.connector.connect(
		host=DB_HOST,
		user=DB_USER,
		password=DB_PASSWORD,
		database=DB_NAME,
		autocommit=False,
	)

conn = get_conn()


# begin code used for login
login_manager = flask_login.LoginManager()
login_manager.init_app(app)


def getUserList():
	cursor = conn.cursor()
	cursor.execute("SELECT username from Users")
	rows = cursor.fetchall()
	cursor.close()
	return rows


class User(flask_login.UserMixin):
	pass


@login_manager.user_loader
def user_loader(username):
	users = getUserList()
	if not(username) or username not in str(users):
		return
	user = User()
	user.id = username
	return user


@login_manager.request_loader
def request_loader(request):
	users = getUserList()
	username = request.form.get('username')
	if not(username) or username not in str(users):
		return
	user = User()
	user.id = username
	cursor = conn.cursor()
	cursor.execute("SELECT password FROM Users WHERE username = '{0}'".format(username))
	data = cursor.fetchall()
	cursor.close()
	pwd = str(data[0][0])
	user.is_authenticated = check_password_hash(pwd, request.form['password'])  # changed: use hash check
	return user


'''
A new page looks like this:
@app.route('new_page_name')
def new_page_function():
	return new_page_html
'''

@app.route('/login', methods=['GET', 'POST'])
def login():
	if request.method == 'GET':
		return '''
			<form action='login' method='POST'>
				<input type='text' name='username' id='username' placeholder='username' />
				<input type='password' name='password' id='password' placeholder='password' />
				<input type='submit' name='submit' />
			</form><br />
			<a href='/'>Home</a>
		'''
	# The request method is POST (page is receiving data)
	username = request.form['username']
	cursor = conn.cursor()
	# check if username is registered
	cursor.execute("SELECT password FROM Users WHERE username = '{0}'".format(username))
	data = cursor.fetchall()
	cursor.close()
	if data:
		pwd = str(data[0][0])
		if check_password_hash(pwd, request.form['password']):  # changed: use hash check
			user = User()
			user.id = username
			flask_login.login_user(user)
			return redirect(url_for('home'))
	# information did not match
	return "<a href='/login'>Try again</a><br />\
			<a href='/register'>or make an account</a>"


@login_manager.unauthorized_handler
def unauthorized_handler():
	return render_template('unauth.html')


# you can specify specific methods (GET/POST) in the function header instead
# of inside the function body
@app.route("/register", methods=['GET'])
def register():
	return render_template('register.html')


@app.route("/register", methods=['POST'])
def register_user():
	try:
		username = request.form.get('username')
		email    = request.form.get('email')
		password = request.form.get('password')
		bio      = request.form.get('bio')
	except:
		print("couldn't find all tokens")
		return redirect(url_for('register'))
	cursor = conn.cursor()
	if isUsernameUnique(username):
		hashed = generate_password_hash(password)  # changed: hash before storing
		cursor.execute(
			"INSERT INTO Users (username, email, password, bio) VALUES ('{0}', '{1}', '{2}', '{3}')".format(
				username, email, hashed, bio or ""))
		conn.commit()
		cursor.close()
		# log user in
		user = User()
		user.id = username
		flask_login.login_user(user)
		return render_template('hello.html', name=username, message='account created')
	else:
		cursor.close()
		print("username already in use")
		return redirect(url_for('register'))


def isUsernameUnique(username):
	# use this to check if a username has already been registered
	cursor = conn.cursor()
	cursor.execute("SELECT username FROM Users WHERE username = '{0}'".format(username))
	rows = cursor.fetchall()
	cursor.close()
	return len(rows) == 0


def getUserIdFromUsername(username):
	cursor = conn.cursor()
	cursor.execute("SELECT user_id FROM Users WHERE username = '{0}'".format(username))
	row = cursor.fetchone()
	cursor.close()
	return row[0] if row else None


def getUsernameFromUserId(uid):
	cursor = conn.cursor()
	cursor.execute("SELECT username FROM Users WHERE user_id = '{0}'".format(uid))
	row = cursor.fetchone()
	cursor.close()
	return row[0] if row else None

# end login code


# begin bracket creation code
@app.route('/create', methods=['GET', 'POST'])
@flask_login.login_required
def create_bracket():
	if request.method == 'POST':
		uid           = getUserIdFromUsername(flask_login.current_user.id)
		title         = request.form.get('title')
		description   = request.form.get('description')
		entrant_count = int(request.form.get('entrant_count'))
		cursor = conn.cursor()

		# 1. insert the bracket row
		cursor.execute(
			"INSERT INTO Brackets (host_id, title, description, entrant_count) VALUES ('{0}', '{1}', '{2}', '{3}')".format(
				uid, title, description or "", entrant_count))
		cursor.execute("SELECT LAST_INSERT_ID()")
		bracket_id = cursor.fetchone()[0]

		# 2. insert all entrants in seed order
		entrant_ids = []
		for seed in range(1, entrant_count + 1):
			entrant_name = request.form.get('entrant_' + str(seed))
			cursor.execute(
				"INSERT INTO Entrants (bracket_id, seed, name) VALUES ('{0}', '{1}', '{2}')".format(
					bracket_id, seed, entrant_name))
			cursor.execute("SELECT LAST_INSERT_ID()")
			entrant_ids.append(cursor.fetchone()[0])

		# 3. create Round 1 matchups (seed pairs: 1v2, 3v4, ...)
		round_1_slots = entrant_count // 2
		for slot in range(1, round_1_slots + 1):
			a = entrant_ids[(slot - 1) * 2]
			b = entrant_ids[(slot - 1) * 2 + 1]
			cursor.execute(
				"INSERT INTO Matchups (bracket_id, round, slot, entrant_a_id, entrant_b_id) VALUES ('{0}', 1, '{1}', '{2}', '{3}')".format(
					bracket_id, slot, a, b))

		# 4. create empty shells for later rounds
		slots = round_1_slots // 2
		round_num = 2
		while slots >= 1:
			for slot in range(1, slots + 1):
				cursor.execute(
					"INSERT INTO Matchups (bracket_id, round, slot) VALUES ('{0}', '{1}', '{2}')".format(
						bracket_id, round_num, slot))
			slots //= 2
			round_num += 1

		conn.commit()
		cursor.close()
		return redirect(url_for('view_bracket', bracket_id=bracket_id))
	else:
		return render_template('create.html')
# end bracket creation code


# begin browse code
def getAllBrackets():
	cursor = conn.cursor()
	cursor.execute(
		"SELECT b.bracket_id, b.title, b.status, b.entrant_count, b.created_at, u.username "
		"FROM Brackets b JOIN Users u ON b.host_id = u.user_id "
		"ORDER BY b.created_at DESC")
	rows = cursor.fetchall()
	cursor.close()
	return rows


@app.route('/browse', methods=['GET'])
def browse():
	brackets = getAllBrackets()
	return render_template('browse.html', brackets=brackets)
# end browse code


# begin bracket view code
def getBracketInfo(bracket_id):
	cursor = conn.cursor()
	cursor.execute(
		"SELECT b.bracket_id, b.title, b.description, b.status, b.entrant_count, u.username "
		"FROM Brackets b JOIN Users u ON b.host_id = u.user_id "
		"WHERE b.bracket_id = '{0}'".format(bracket_id))
	row = cursor.fetchone()
	cursor.close()
	return row


def getMatchupsForBracket(bracket_id):
	cursor = conn.cursor()
	cursor.execute(
		"SELECT m.matchup_id, m.round, m.slot, ea.name, eb.name, ew.name, m.votes_a, m.votes_b, "
		"m.entrant_a_id, m.entrant_b_id "  # added: needed for voting/predictions forms
		"FROM Matchups m "
		"LEFT JOIN Entrants ea ON ea.entrant_id = m.entrant_a_id "
		"LEFT JOIN Entrants eb ON eb.entrant_id = m.entrant_b_id "
		"LEFT JOIN Entrants ew ON ew.entrant_id = m.winner_entrant_id "
		"WHERE m.bracket_id = '{0}' "
		"ORDER BY m.round, m.slot".format(bracket_id))
	rows = cursor.fetchall()
	cursor.close()
	return rows


@app.route('/bracket<bracket_id>', methods=['GET'])
def view_bracket(bracket_id):
	bracket  = getBracketInfo(bracket_id)
	matchups = getMatchupsForBracket(bracket_id)

	# added: fetch current user's predictions and comments
	user_predictions = {}
	comments = {}
	is_host = False
	if flask_login.current_user.is_authenticated:
		uid = getUserIdFromUsername(flask_login.current_user.id)
		cursor = conn.cursor()
		cursor.execute(
			"SELECT p.matchup_id, p.pick_id FROM Predictions p "
			"JOIN Matchups m ON m.matchup_id = p.matchup_id "
			"WHERE m.bracket_id = '{0}' AND p.user_id = '{1}'".format(bracket_id, uid))
		for row in cursor.fetchall():
			user_predictions[row[0]] = row[1]
		cursor.close()
		is_host = (flask_login.current_user.id == bracket[5])

	cursor = conn.cursor()
	cursor.execute(
		"SELECT c.matchup_id, u.username, c.body, c.created_at "
		"FROM Comments c JOIN Users u ON c.user_id = u.user_id "
		"JOIN Matchups m ON m.matchup_id = c.matchup_id "
		"WHERE m.bracket_id = '{0}' AND m.round = 1 "
		"ORDER BY c.created_at ASC".format(bracket_id))
	for row in cursor.fetchall():
		comments.setdefault(row[0], []).append(row)
	cursor.close()

	return render_template('bracket.html', bracket=bracket, matchups=matchups,
		user_predictions=user_predictions, comments=comments, is_host=is_host)
# end bracket view code


# begin predictions code
@app.route('/predict/<bracket_id>', methods=['POST'])
@flask_login.login_required
def submit_predictions(bracket_id):
	uid = getUserIdFromUsername(flask_login.current_user.id)
	cursor = conn.cursor()
	cursor.execute(
		"SELECT matchup_id FROM Matchups WHERE bracket_id = '{0}' AND round = 1".format(bracket_id))
	matchups = cursor.fetchall()
	try:
		for (matchup_id,) in matchups:
			pick = request.form.get('pick_{0}'.format(matchup_id))
			if pick:
				cursor.execute(
					"INSERT INTO Predictions (user_id, matchup_id, pick_id) VALUES ('{0}', '{1}', '{2}')".format(
						uid, matchup_id, pick))
		conn.commit()
	except Exception as e:
		conn.rollback()
		print("Prediction error:", e)
	cursor.close()
	return redirect(url_for('view_bracket', bracket_id=bracket_id))
# end predictions code


# begin voting code
@app.route('/vote/<matchup_id>', methods=['POST'])
@flask_login.login_required
def vote(matchup_id):
	uid        = getUserIdFromUsername(flask_login.current_user.id)
	entrant_id = request.form.get('entrant_id')
	side       = request.form.get('side')  # 'a' or 'b'
	cursor = conn.cursor()
	try:
		cursor.execute(
			"INSERT INTO Votes (user_id, matchup_id, entrant_id) VALUES ('{0}', '{1}', '{2}')".format(
				uid, matchup_id, entrant_id))
		# atomic increment - no read-then-update
		if side == 'a':
			cursor.execute(
				"UPDATE Matchups SET votes_a = votes_a + 1 WHERE matchup_id = '{0}'".format(matchup_id))
		else:
			cursor.execute(
				"UPDATE Matchups SET votes_b = votes_b + 1 WHERE matchup_id = '{0}'".format(matchup_id))
		conn.commit()
	except Exception as e:
		conn.rollback()
		print("Vote error:", e)
	cursor.close()
	cursor = conn.cursor()
	cursor.execute("SELECT bracket_id FROM Matchups WHERE matchup_id = '{0}'".format(matchup_id))
	row = cursor.fetchone()
	cursor.close()
	return redirect(url_for('view_bracket', bracket_id=row[0]))
# end voting code


# begin start round code
@app.route('/start_round/<bracket_id>', methods=['POST'])
@flask_login.login_required
def start_round(bracket_id):
	cursor = conn.cursor()
	cursor.execute("SELECT host_id FROM Brackets WHERE bracket_id = '{0}'".format(bracket_id))
	row = cursor.fetchone()
	cursor.close()
	uid = getUserIdFromUsername(flask_login.current_user.id)
	if row[0] != uid:
		return "Only the host can start the round", 403
	cursor = conn.cursor()
	cursor.execute("UPDATE Brackets SET status = 'round_1' WHERE bracket_id = '{0}'".format(bracket_id))
	conn.commit()
	cursor.close()
	return redirect(url_for('view_bracket', bracket_id=bracket_id))
# end start round code


# begin close round code
@app.route('/close_round/<bracket_id>', methods=['POST'])
@flask_login.login_required
def close_round(bracket_id):
	cursor = conn.cursor()
	cursor.execute("SELECT status, host_id FROM Brackets WHERE bracket_id = '{0}'".format(bracket_id))
	row = cursor.fetchone()
	cursor.close()
	if not row:
		return "Bracket not found", 404
	status, host_id = row
	uid = getUserIdFromUsername(flask_login.current_user.id)
	if host_id != uid:
		return "Only the host can close a round", 403
	if not status.startswith('round_'):
		return "No active round to close", 400
	current_round = int(status.split('_')[1])
	cursor = conn.cursor()
	cursor.callproc('close_round', [bracket_id, current_round])
	conn.commit()
	cursor.close()
	return redirect(url_for('view_bracket', bracket_id=bracket_id))
# end close round code


# begin leaderboard code
@app.route('/leaderboard', methods=['GET'])
def leaderboard():
	cursor = conn.cursor()
	cursor.execute(
		"SELECT u.username, "
		"SUM(p.points) AS total_points, "
		"RANK() OVER (ORDER BY SUM(p.points) DESC) AS rnk, "
		"DENSE_RANK() OVER (ORDER BY SUM(p.points) DESC) AS dense_rnk, "
		"PERCENT_RANK() OVER (ORDER BY SUM(p.points) DESC) AS pct_rnk "
		"FROM Users u JOIN Predictions p ON p.user_id = u.user_id "
		"GROUP BY u.user_id, u.username "
		"ORDER BY total_points DESC")
	rows = cursor.fetchall()
	cursor.close()
	current_username = None
	if flask_login.current_user.is_authenticated:
		current_username = flask_login.current_user.id
	return render_template('leaderboard.html', rows=rows, current_username=current_username)
# end leaderboard code


# begin champion path code
@app.route('/champion/<bracket_id>', methods=['GET'])
def champion_path(bracket_id):
	cursor = conn.cursor()
	cursor.execute(
		"SELECT MAX(round) FROM Matchups WHERE bracket_id = '{0}'".format(bracket_id))
	max_round = cursor.fetchone()[0]
	cursor.execute(
		"SELECT winner_entrant_id FROM Matchups "
		"WHERE bracket_id = '{0}' AND round = '{1}'".format(bracket_id, max_round))
	row = cursor.fetchone()
	if not row or not row[0]:
		cursor.close()
		return "Champion not yet determined", 400
	cursor.execute(
		"WITH RECURSIVE path AS ( "
		"SELECT m.matchup_id, m.round, m.slot, m.winner_entrant_id, "
		"m.entrant_a_id, m.entrant_b_id, ea.name AS name_a, eb.name AS name_b, ew.name AS winner_name "
		"FROM Matchups m "
		"LEFT JOIN Entrants ea ON ea.entrant_id = m.entrant_a_id "
		"LEFT JOIN Entrants eb ON eb.entrant_id = m.entrant_b_id "
		"LEFT JOIN Entrants ew ON ew.entrant_id = m.winner_entrant_id "
		"WHERE m.bracket_id = '{0}' AND m.round = '{1}' "
		"UNION ALL "
		"SELECT m.matchup_id, m.round, m.slot, m.winner_entrant_id, "
		"m.entrant_a_id, m.entrant_b_id, ea.name, eb.name, ew.name "
		"FROM Matchups m "
		"LEFT JOIN Entrants ea ON ea.entrant_id = m.entrant_a_id "
		"LEFT JOIN Entrants eb ON eb.entrant_id = m.entrant_b_id "
		"LEFT JOIN Entrants ew ON ew.entrant_id = m.winner_entrant_id "
		"JOIN path p ON m.bracket_id = '{0}' "
		"AND m.round = p.round - 1 "
		"AND (m.entrant_a_id = p.winner_entrant_id OR m.entrant_b_id = p.winner_entrant_id) "
		") "
		"SELECT * FROM path ORDER BY round ASC".format(bracket_id, max_round))
	path_rows = cursor.fetchall()
	cursor.close()
	return render_template('champion.html', path_rows=path_rows, bracket_id=bracket_id)
# end champion path code


# begin user profile code
@app.route('/user/<username>', methods=['GET'])
def user_profile(username):
	cursor = conn.cursor()
	cursor.execute(
		"SELECT user_id, username, bio, created_at FROM Users WHERE username = '{0}'".format(username))
	user_row = cursor.fetchone()
	if not user_row:
		cursor.close()
		return "User not found", 404
	uid = user_row[0]
	cursor.execute(
		"SELECT COUNT(*), SUM(points), SUM(is_correct) FROM Predictions WHERE user_id = '{0}'".format(uid))
	stats = cursor.fetchone()
	cursor.execute(
		"SELECT a.name, a.description FROM Achievements a "
		"JOIN User_Achievements ua ON ua.code = a.code "
		"WHERE ua.user_id = '{0}'".format(uid))
	achievements = cursor.fetchall()
	cursor.execute(
		"SELECT bracket_id, title, status FROM Brackets WHERE host_id = '{0}'".format(uid))
	hosted = cursor.fetchall()
	cursor.execute(
		"SELECT u.username FROM Follows f JOIN Users u ON u.user_id = f.follower_id "
		"WHERE f.followed_id = '{0}'".format(uid))
	followers = cursor.fetchall()
	cursor.execute(
		"SELECT u.username FROM Follows f JOIN Users u ON u.user_id = f.followed_id "
		"WHERE f.follower_id = '{0}'".format(uid))
	following = cursor.fetchall()
	is_following = False
	if flask_login.current_user.is_authenticated:
		current_uid = getUserIdFromUsername(flask_login.current_user.id)
		cursor.execute(
			"SELECT 1 FROM Follows WHERE follower_id = '{0}' AND followed_id = '{1}'".format(
				current_uid, uid))
		is_following = cursor.fetchone() is not None
	cursor.close()
	return render_template('profile.html', user_row=user_row, stats=stats,
		achievements=achievements, hosted=hosted, followers=followers,
		following=following, is_following=is_following)
# end user profile code


# begin follow code
@app.route('/follow/<username>', methods=['POST'])
@flask_login.login_required
def follow(username):
	current_uid = getUserIdFromUsername(flask_login.current_user.id)
	target_uid  = getUserIdFromUsername(username)
	cursor = conn.cursor()
	try:
		cursor.execute(
			"INSERT INTO Follows (follower_id, followed_id) VALUES ('{0}', '{1}')".format(
				current_uid, target_uid))
		conn.commit()
	except:
		conn.rollback()
	cursor.close()
	return redirect(url_for('user_profile', username=username))


@app.route('/unfollow/<username>', methods=['POST'])
@flask_login.login_required
def unfollow(username):
	current_uid = getUserIdFromUsername(flask_login.current_user.id)
	target_uid  = getUserIdFromUsername(username)
	cursor = conn.cursor()
	cursor.execute(
		"DELETE FROM Follows WHERE follower_id = '{0}' AND followed_id = '{1}'".format(
			current_uid, target_uid))
	conn.commit()
	cursor.close()
	return redirect(url_for('user_profile', username=username))
# end follow code


# begin comments code
@app.route('/comment/<matchup_id>', methods=['POST'])
@flask_login.login_required
def add_comment(matchup_id):
	uid  = getUserIdFromUsername(flask_login.current_user.id)
	body = request.form.get('body', '').strip()
	if body:
		cursor = conn.cursor()
		cursor.execute(
			"INSERT INTO Comments (user_id, matchup_id, body) VALUES ('{0}', '{1}', '{2}')".format(
				uid, matchup_id, body))
		conn.commit()
		cursor.close()
	cursor = conn.cursor()
	cursor.execute("SELECT bracket_id FROM Matchups WHERE matchup_id = '{0}'".format(matchup_id))
	row = cursor.fetchone()
	cursor.close()
	return redirect(url_for('view_bracket', bracket_id=row[0]))
# end comments code


# begin admin code
@app.route('/admin', methods=['GET', 'POST'])
@flask_login.login_required
def admin():
	if flask_login.current_user.id != 'admin':
		return "Access denied", 403
	results = None
	error   = None
	query   = ''
	if request.method == 'POST':
		query = request.form.get('query', '')
		cursor = conn.cursor()
		try:
			cursor.execute(query)
			if cursor.description:
				results = {'columns': [d[0] for d in cursor.description],
				           'rows': cursor.fetchall()}
			conn.commit()
		except Exception as e:
			error = str(e)
			conn.rollback()
		cursor.close()
	return render_template('admin.html', query=query, results=results, error=error)
# end admin code


# default page
@app.route('/', methods=['GET', 'POST'])
def home():
	if request.method == 'POST':
		flask_login.logout_user()
	try:
		username = flask_login.current_user.id
		return render_template('hello.html', name=username, message='welcome to VERSUS')
	except AttributeError:  # not logged in
		return render_template('hello.html', message=None)


if __name__ == "__main__":
	# this is invoked when in the shell you run
	# $ python app.py
	app.debug = True
	app.run(port=5001, debug=True)
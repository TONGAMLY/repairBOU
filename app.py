from flask import Flask, render_template
from routes.auth_routes import auth_bp
from routes.dashboard_routes import dashboard_bp


app = Flask(__name__)
app.secret_key = "fixtrack_secret_key_dev"
app.register_blueprint(auth_bp)
app.register_blueprint(dashboard_bp)

@app.route('/')
def accueil():
    return render_template('accueil.html')
@app.route('/a-propos')
def a_propos():
    return render_template('a_propos.html')




if __name__ == '__main__':
    app.run(debug=True)
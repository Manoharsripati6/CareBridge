from flask import Flask,render_template

#initialising app
app=Flask(__name__)


#route for landing page
@app.route('/')
def index():
    return render_template('index.html')


#main function
if __name__ == "__main__":
    app.run(debug=True)
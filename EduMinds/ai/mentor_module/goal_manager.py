from database_manager import create_student_goal, get_student_goals, update_goal_status

def add_goal(username, title, description, target_date):
    """
    Adds a new academic goal.
    """
    create_student_goal(username, title, description, target_date)
    return True

def list_goals(username):
    """
    Retrieves all goals for the student.
    """
    return get_student_goals(username)

def complete_goal(username, goal_id):
    """
    Marks a goal as completed.
    """
    update_goal_status(goal_id, username, 'completed')
    return True

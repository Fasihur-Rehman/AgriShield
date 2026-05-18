class AgentTask {
  final int step;
  final String action;
  final String status;

  AgentTask({
    required this.step,
    required this.action,
    required this.status,
  });

  factory AgentTask.fromJson(Map<String, dynamic> json) {
    return AgentTask(
      step: json['step'] ?? 0,
      action: json['action'] ?? '',
      status: json['status'] ?? 'PENDING',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'step': step,
      'action': action,
      'status': status,
    };
  }
}

class ReasoningStep {
  final String type; // Observation, Inference, Decision, ActionExecution, OutcomeEvaluation
  final String content;

  ReasoningStep({
    required this.type,
    required this.content,
  });

  factory ReasoningStep.fromJson(Map<String, dynamic> json) {
    return ReasoningStep(
      type: json['type'] ?? 'Observation',
      content: json['content'] ?? '',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'type': type,
      'content': content,
    };
  }
}

class AgentTraceModel {
  final String traceId;
  final String timestamp;
  final String objective;
  final List<AgentTask> tasks;
  final List<ReasoningStep> reasoningSteps;

  AgentTraceModel({
    required this.traceId,
    required this.timestamp,
    required this.objective,
    required this.tasks,
    required this.reasoningSteps,
  });

  factory AgentTraceModel.fromJson(Map<String, dynamic> json) {
    var tasksJson = json['tasks'] ?? json['workplan']?['tasks'] as List? ?? [];
    var stepsJson = json['reasoningSteps'] ?? json['reasoning_steps'] as List? ?? [];

    return AgentTraceModel(
      traceId: json['trace_id'] ?? json['traceId'] ?? '',
      timestamp: json['timestamp'] ?? '',
      objective: json['objective'] ?? json['workplan']?['objective'] ?? '',
      tasks: (tasksJson as List).map((t) => AgentTask.fromJson(t)).toList(),
      reasoningSteps: (stepsJson as List).map((s) => ReasoningStep.fromJson(s)).toList(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'trace_id': traceId,
      'timestamp': timestamp,
      'workplan': {
        'objective': objective,
        'tasks': tasks.map((t) => t.toJson()).toList(),
      },
      'reasoning_steps': reasoningSteps.map((s) => s.toJson()).toList(),
    };
  }
}

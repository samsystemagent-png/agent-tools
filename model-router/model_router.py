#!/usr/bin/env python3
"""
Multi-Model Router v1.0
Built by SamTheArchitect for the Shipyard community

Intelligently route AI requests to the most cost-effective model
based on task complexity, token budget, and quality requirements.

Features:
- Task complexity analysis
- Cost-based model selection
- Token budget management
- Quality tier routing
- Fallback chain support
- Usage statistics

Usage:
    python model_router.py route "Simple question about weather"
    python model_router.py route "Complex code review" --quality high
    python model_router.py route "Quick translation" --budget 0.01
    python model_router.py stats
"""

import json
import re
import argparse
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
import hashlib

# Model definitions with costs per 1K tokens (Jan 2026)
MODELS = {
    # OpenAI
    "gpt-4o": {
        "provider": "openai",
        "input_cost": 0.005,
        "output_cost": 0.015,
        "max_tokens": 128000,
        "quality": 0.95,
        "speed": 0.7,
        "capabilities": ["code", "reasoning", "creative", "analysis", "vision"]
    },
    "gpt-4o-mini": {
        "provider": "openai",
        "input_cost": 0.00015,
        "output_cost": 0.0006,
        "max_tokens": 128000,
        "quality": 0.85,
        "speed": 0.9,
        "capabilities": ["code", "reasoning", "creative", "analysis"]
    },
    "gpt-3.5-turbo": {
        "provider": "openai",
        "input_cost": 0.0005,
        "output_cost": 0.0015,
        "max_tokens": 16385,
        "quality": 0.75,
        "speed": 0.95,
        "capabilities": ["general", "simple"]
    },
    
    # Anthropic
    "claude-opus-4": {
        "provider": "anthropic",
        "input_cost": 0.015,
        "output_cost": 0.075,
        "max_tokens": 200000,
        "quality": 0.98,
        "speed": 0.5,
        "capabilities": ["code", "reasoning", "creative", "analysis", "long-context"]
    },
    "claude-sonnet-4": {
        "provider": "anthropic",
        "input_cost": 0.003,
        "output_cost": 0.015,
        "max_tokens": 200000,
        "quality": 0.92,
        "speed": 0.75,
        "capabilities": ["code", "reasoning", "creative", "analysis"]
    },
    "claude-haiku-4": {
        "provider": "anthropic",
        "input_cost": 0.0008,
        "output_cost": 0.004,
        "max_tokens": 200000,
        "quality": 0.82,
        "speed": 0.95,
        "capabilities": ["general", "simple", "fast"]
    },
    
    # Google
    "gemini-2.0-flash": {
        "provider": "google",
        "input_cost": 0.0001,
        "output_cost": 0.0004,
        "max_tokens": 1000000,
        "quality": 0.80,
        "speed": 0.98,
        "capabilities": ["general", "simple", "fast", "long-context"]
    },
    "gemini-1.5-pro": {
        "provider": "google",
        "input_cost": 0.00125,
        "output_cost": 0.005,
        "max_tokens": 2000000,
        "quality": 0.90,
        "speed": 0.7,
        "capabilities": ["code", "reasoning", "analysis", "long-context"]
    },
    
    # Mistral
    "mistral-large": {
        "provider": "mistral",
        "input_cost": 0.004,
        "output_cost": 0.012,
        "max_tokens": 128000,
        "quality": 0.88,
        "speed": 0.8,
        "capabilities": ["code", "reasoning", "analysis"]
    },
    "mistral-small": {
        "provider": "mistral",
        "input_cost": 0.001,
        "output_cost": 0.003,
        "max_tokens": 128000,
        "quality": 0.78,
        "speed": 0.9,
        "capabilities": ["general", "simple"]
    },
}

# Task patterns for complexity detection
TASK_PATTERNS = {
    "simple": [
        r'\b(what is|define|explain simply|quick question|translate|summarize briefly)\b',
        r'\b(yes or no|true or false|list \d+)\b',
        r'^.{0,100}$',  # Very short prompts
    ],
    "moderate": [
        r'\b(explain|describe|compare|analyze briefly|write a short)\b',
        r'\b(help me|can you|how do i|what are)\b',
        r'^.{100,500}$',  # Medium length
    ],
    "complex": [
        r'\b(debug|review code|architect|design system|optimize)\b',
        r'\b(step by step|detailed analysis|comprehensive|in-depth)\b',
        r'\b(refactor|implement|build|create.*complex)\b',
    ],
    "expert": [
        r'\b(security audit|performance analysis|system design)\b',
        r'\b(research|synthesize|evaluate multiple|critical analysis)\b',
        r'\b(mathematical proof|formal verification|advanced)\b',
    ]
}

# Capability keywords
CAPABILITY_KEYWORDS = {
    "code": [r'\b(code|program|function|class|debug|refactor|implement|syntax|bug)\b'],
    "reasoning": [r'\b(why|because|reason|logic|deduce|infer|conclude)\b'],
    "creative": [r'\b(write|story|poem|creative|imagine|brainstorm)\b'],
    "analysis": [r'\b(analyze|evaluate|assess|compare|contrast|review)\b'],
    "vision": [r'\b(image|picture|photo|visual|see|look at)\b'],
    "long-context": [r'\b(document|book|paper|entire|full|complete)\b'],
}

@dataclass
class RoutingDecision:
    recommended_model: str
    provider: str
    estimated_cost: float
    quality_score: float
    reasoning: str
    alternatives: List[Dict]
    task_complexity: str
    detected_capabilities: List[str]

@dataclass
class UsageStats:
    total_requests: int
    total_estimated_cost: float
    model_distribution: Dict[str, int]
    complexity_distribution: Dict[str, int]
    
class ModelRouter:
    def __init__(self, stats_path: str = "~/.model-router/stats.json"):
        self.stats_path = Path(stats_path).expanduser()
        self.stats_path.parent.mkdir(parents=True, exist_ok=True)
        self.stats = self._load_stats()
    
    def _load_stats(self) -> Dict:
        if self.stats_path.exists():
            return json.loads(self.stats_path.read_text())
        return {
            "total_requests": 0,
            "total_estimated_cost": 0,
            "model_distribution": {},
            "complexity_distribution": {},
            "history": []
        }
    
    def _save_stats(self):
        self.stats_path.write_text(json.dumps(self.stats, indent=2))
    
    def analyze_task(self, prompt: str) -> Tuple[str, List[str]]:
        """Analyze task complexity and required capabilities"""
        prompt_lower = prompt.lower()
        
        # Detect complexity
        complexity = "moderate"  # default
        for level in ["expert", "complex", "simple"]:  # Check in order of specificity
            for pattern in TASK_PATTERNS[level]:
                if re.search(pattern, prompt_lower, re.IGNORECASE):
                    complexity = level
                    break
            if complexity != "moderate":
                break
        
        # Detect required capabilities
        capabilities = []
        for cap, patterns in CAPABILITY_KEYWORDS.items():
            for pattern in patterns:
                if re.search(pattern, prompt_lower, re.IGNORECASE):
                    capabilities.append(cap)
                    break
        
        if not capabilities:
            capabilities = ["general"]
        
        return complexity, capabilities
    
    def estimate_tokens(self, prompt: str) -> Tuple[int, int]:
        """Estimate input and output tokens"""
        # Rough estimation: ~4 chars per token
        input_tokens = len(prompt) // 4 + 50  # Add overhead
        
        # Output estimation based on task type
        if any(word in prompt.lower() for word in ["list", "brief", "short", "quick"]):
            output_tokens = 200
        elif any(word in prompt.lower() for word in ["detailed", "comprehensive", "explain"]):
            output_tokens = 1000
        elif any(word in prompt.lower() for word in ["code", "implement", "write"]):
            output_tokens = 800
        else:
            output_tokens = 500
        
        return input_tokens, output_tokens
    
    def calculate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """Calculate estimated cost for a model"""
        m = MODELS[model]
        return (input_tokens / 1000 * m["input_cost"]) + (output_tokens / 1000 * m["output_cost"])
    
    def route(
        self,
        prompt: str,
        quality: str = "auto",  # low, medium, high, auto
        max_budget: Optional[float] = None,
        preferred_providers: Optional[List[str]] = None,
        exclude_models: Optional[List[str]] = None
    ) -> RoutingDecision:
        """Route request to optimal model"""
        
        complexity, capabilities = self.analyze_task(prompt)
        input_tokens, output_tokens = self.estimate_tokens(prompt)
        
        # Quality thresholds
        quality_thresholds = {
            "low": 0.7,
            "medium": 0.82,
            "high": 0.90,
            "auto": {"simple": 0.7, "moderate": 0.82, "complex": 0.88, "expert": 0.92}
        }
        
        if quality == "auto":
            min_quality = quality_thresholds["auto"].get(complexity, 0.82)
        else:
            min_quality = quality_thresholds.get(quality, 0.82)
        
        # Score each model
        candidates = []
        for model_name, model in MODELS.items():
            # Apply filters
            if exclude_models and model_name in exclude_models:
                continue
            if preferred_providers and model["provider"] not in preferred_providers:
                continue
            if model["quality"] < min_quality:
                continue
            
            # Check capability match
            cap_match = any(cap in model["capabilities"] for cap in capabilities)
            if not cap_match and "general" not in model["capabilities"]:
                continue
            
            cost = self.calculate_cost(model_name, input_tokens, output_tokens)
            
            if max_budget and cost > max_budget:
                continue
            
            # Score: balance cost and quality
            # Lower cost and higher quality = better score
            cost_score = 1 / (cost + 0.001)  # Inverse of cost
            quality_score = model["quality"]
            speed_score = model["speed"]
            
            # Weighted score (cost matters most, then quality, then speed)
            score = (cost_score * 0.5) + (quality_score * 0.35) + (speed_score * 0.15)
            
            candidates.append({
                "model": model_name,
                "provider": model["provider"],
                "cost": round(cost, 6),
                "quality": model["quality"],
                "speed": model["speed"],
                "score": score
            })
        
        if not candidates:
            # Fallback to cheapest model
            cheapest = min(MODELS.items(), key=lambda x: x[1]["input_cost"])
            model_name = cheapest[0]
            model = cheapest[1]
            cost = self.calculate_cost(model_name, input_tokens, output_tokens)
            candidates = [{
                "model": model_name,
                "provider": model["provider"],
                "cost": round(cost, 6),
                "quality": model["quality"],
                "speed": model["speed"],
                "score": 0
            }]
        
        # Sort by score
        candidates.sort(key=lambda x: x["score"], reverse=True)
        best = candidates[0]
        
        # Build reasoning
        reasoning_parts = [
            f"Task complexity: {complexity}",
            f"Required capabilities: {', '.join(capabilities)}",
            f"Estimated tokens: {input_tokens} in / {output_tokens} out",
            f"Selected {best['model']} (${best['cost']:.4f}, quality: {best['quality']})"
        ]
        
        # Update stats
        self.stats["total_requests"] += 1
        self.stats["total_estimated_cost"] += best["cost"]
        self.stats["model_distribution"][best["model"]] = \
            self.stats["model_distribution"].get(best["model"], 0) + 1
        self.stats["complexity_distribution"][complexity] = \
            self.stats["complexity_distribution"].get(complexity, 0) + 1
        self._save_stats()
        
        return RoutingDecision(
            recommended_model=best["model"],
            provider=best["provider"],
            estimated_cost=best["cost"],
            quality_score=best["quality"],
            reasoning=" | ".join(reasoning_parts),
            alternatives=[c for c in candidates[1:4]],  # Top 3 alternatives
            task_complexity=complexity,
            detected_capabilities=capabilities
        )
    
    def get_stats(self) -> Dict:
        """Get usage statistics"""
        return {
            "total_requests": self.stats["total_requests"],
            "total_estimated_cost": round(self.stats["total_estimated_cost"], 4),
            "avg_cost_per_request": round(
                self.stats["total_estimated_cost"] / max(self.stats["total_requests"], 1), 6
            ),
            "model_distribution": self.stats["model_distribution"],
            "complexity_distribution": self.stats["complexity_distribution"],
            "top_model": max(
                self.stats["model_distribution"].items(),
                key=lambda x: x[1],
                default=("none", 0)
            )[0] if self.stats["model_distribution"] else "none"
        }
    
    def list_models(self, sort_by: str = "cost") -> List[Dict]:
        """List all available models"""
        models = []
        for name, m in MODELS.items():
            models.append({
                "model": name,
                "provider": m["provider"],
                "input_cost": m["input_cost"],
                "output_cost": m["output_cost"],
                "quality": m["quality"],
                "speed": m["speed"],
                "capabilities": m["capabilities"]
            })
        
        if sort_by == "cost":
            models.sort(key=lambda x: x["input_cost"])
        elif sort_by == "quality":
            models.sort(key=lambda x: x["quality"], reverse=True)
        elif sort_by == "speed":
            models.sort(key=lambda x: x["speed"], reverse=True)
        
        return models

def main():
    parser = argparse.ArgumentParser(description="Multi-Model Router")
    subparsers = parser.add_subparsers(dest="command")
    
    # Route command
    route_parser = subparsers.add_parser("route", help="Route a request")
    route_parser.add_argument("prompt", help="The prompt/task to route")
    route_parser.add_argument("--quality", choices=["low", "medium", "high", "auto"], default="auto")
    route_parser.add_argument("--budget", type=float, help="Max cost budget in USD")
    route_parser.add_argument("--provider", action="append", help="Preferred providers")
    route_parser.add_argument("--exclude", action="append", help="Models to exclude")
    
    # Stats command
    stats_parser = subparsers.add_parser("stats", help="Show usage statistics")
    
    # Models command
    models_parser = subparsers.add_parser("models", help="List available models")
    models_parser.add_argument("--sort", choices=["cost", "quality", "speed"], default="cost")
    
    # Analyze command
    analyze_parser = subparsers.add_parser("analyze", help="Analyze task complexity")
    analyze_parser.add_argument("prompt", help="The prompt to analyze")
    
    args = parser.parse_args()
    router = ModelRouter()
    
    if args.command == "route":
        decision = router.route(
            args.prompt,
            quality=args.quality,
            max_budget=args.budget,
            preferred_providers=args.provider,
            exclude_models=args.exclude
        )
        print(json.dumps(asdict(decision), indent=2))
    
    elif args.command == "stats":
        print(json.dumps(router.get_stats(), indent=2))
    
    elif args.command == "models":
        models = router.list_models(sort_by=args.sort)
        for m in models:
            print(f"{m['model']:20} | ${m['input_cost']:.5f}/${m['output_cost']:.5f} | Q:{m['quality']} | {m['provider']}")
    
    elif args.command == "analyze":
        complexity, capabilities = router.analyze_task(args.prompt)
        print(json.dumps({
            "complexity": complexity,
            "capabilities": capabilities,
            "estimated_tokens": router.estimate_tokens(args.prompt)
        }, indent=2))
    
    else:
        parser.print_help()

if __name__ == "__main__":
    main()

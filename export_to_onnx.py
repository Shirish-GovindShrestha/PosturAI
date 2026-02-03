"""
Export the GRU-based ExerciseClassifier to ONNX format.
The model expects 45 frames of input with 111 features per frame.
"""

import torch
import torch.nn as nn
import argparse
from pathlib import Path


class ExerciseClassifier(nn.Module):
    """GRU-based exercise classifier matching the training architecture."""
    
    def __init__(
        self,
        num_classes=5,
        input_dim=111,
        hidden_dim=128,
        lstm_num_layers=1,
        use_bilstm=False,
        dropout=0.2
    ):
        super().__init__()

        self.use_bilstm = use_bilstm

        # --- GRU for temporal modeling ---
        self.gru = nn.GRU(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=lstm_num_layers,
            batch_first=True,
            bidirectional=use_bilstm,
            dropout=dropout if lstm_num_layers > 1 else 0
        )

        # --- Classifier head ---
        fc_input_dim = hidden_dim * 2 if use_bilstm else hidden_dim
        self.fc = nn.Sequential(
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(fc_input_dim, num_classes)
        )

    def forward(self, x, h0=None):
        # GRU processing
        gru_out, h_n = self.gru(x, h0)

        # --- Last hidden state ---
        if self.use_bilstm:
            forward_last = h_n[-2]
            backward_last = h_n[-1]
            last_hidden = torch.cat([forward_last, backward_last], dim=1)
        else:
            last_hidden = h_n[-1]

        # --- Classification ---
        logits = self.fc(last_hidden)
        return logits


def export_to_onnx(
    checkpoint_path: str,
    output_path: str = "exercise_classifier.onnx",
    sequence_length: int = 45,
    input_dim: int = 111,
    opset_version: int = 14
):
    """
    Export the trained GRU model to ONNX format.
    
    Args:
        checkpoint_path: Path to the saved PyTorch checkpoint (.pth file)
        output_path: Path for the output ONNX file
        sequence_length: Number of frames expected (default: 45)
        input_dim: Input feature dimension (default: 111 = 99 landmarks + 12 angles)
        opset_version: ONNX opset version (default: 14)
    """
    print(f"📦 Loading checkpoint from {checkpoint_path}...")
    
    # Load checkpoint
    checkpoint = torch.load(checkpoint_path, map_location='cpu', weights_only=False)
    
    # Extract model configuration
    config = checkpoint.get('config', {})
    num_classes = checkpoint.get('num_classes', 4)
    label_map = checkpoint.get('label_map', {})
    
    # Get model hyperparameters from checkpoint config
    hidden_dim = config.get('hidden_dim', 128)
    lstm_num_layers = config.get('lstm_num_layers', 1)
    use_bilstm = config.get('use_bilstm', False)
    dropout = config.get('dropout', 0.2)
    saved_input_dim = config.get('input_dim', input_dim)
    
    print(f"📊 Model Configuration:")
    print(f"   - Number of classes: {num_classes}")
    print(f"   - Input dimension: {saved_input_dim}")
    print(f"   - Hidden dimension: {hidden_dim}")
    print(f"   - GRU layers: {lstm_num_layers}")
    print(f"   - Bidirectional: {use_bilstm}")
    print(f"   - Dropout: {dropout}")
    print(f"   - Sequence length: {sequence_length}")
    print(f"   - Label map: {label_map}")
    
    # Create model with saved configuration
    model = ExerciseClassifier(
        num_classes=num_classes,
        input_dim=saved_input_dim,
        hidden_dim=hidden_dim,
        lstm_num_layers=lstm_num_layers,
        use_bilstm=use_bilstm,
        dropout=0.0  # Set dropout to 0 for inference
    )
    
    # Load weights
    model.load_state_dict(checkpoint['model_state_dict'])
    model.eval()
    
    print(f"\n🔄 Exporting to ONNX...")
    
    # Create dummy input: [batch_size, sequence_length, input_dim]
    # Using 45 frames as specified
    dummy_input = torch.randn(1, sequence_length, saved_input_dim)
    
    # Export to ONNX
    torch.onnx.export(
        model,
        dummy_input,
        output_path,
        export_params=True,
        opset_version=opset_version,
        do_constant_folding=True,
        input_names=['input'],
        output_names=['output'],
        dynamic_axes={
            'input': {0: 'batch_size'},  # Allow variable batch size
            'output': {0: 'batch_size'}
        }
    )
    
    print(f"✅ Model exported to {output_path}")
    
    # Verify the exported model
    try:
        import onnx
        import onnxruntime as ort
        
        print(f"\n🔍 Verifying ONNX model...")
        
        # Check model validity
        onnx_model = onnx.load(output_path)
        onnx.checker.check_model(onnx_model)
        print("   ✓ ONNX model structure is valid")
        
        # Test inference
        ort_session = ort.InferenceSession(output_path)
        test_input = dummy_input.numpy()
        outputs = ort_session.run(None, {'input': test_input})
        
        print(f"   ✓ Test inference successful")
        print(f"   - Input shape: {test_input.shape}")
        print(f"   - Output shape: {outputs[0].shape}")
        print(f"   - Output (logits): {outputs[0][0]}")
        
    except ImportError:
        print("⚠️  Install 'onnx' and 'onnxruntime' packages to verify the exported model")
    
    print(f"\n📁 ONNX file saved to: {Path(output_path).absolute()}")
    print(f"\n💡 To use in the web app, copy the ONNX file to:")
    print(f"   Backend/PosturAI/static/models/exercise_classifier.onnx")
    
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Export ExerciseClassifier to ONNX")
    parser.add_argument(
        "--checkpoint",
        type=str,
        default="saved_models/lstm_classifier_best.pth",
        help="Path to the PyTorch checkpoint file"
    )
    parser.add_argument(
        "--output",
        type=str,
        default="exercise_classifier.onnx",
        help="Output ONNX file path"
    )
    parser.add_argument(
        "--sequence-length",
        type=int,
        default=45,
        help="Number of frames in the input sequence (default: 45)"
    )
    parser.add_argument(
        "--input-dim",
        type=int,
        default=111,
        help="Input feature dimension (default: 111)"
    )
    parser.add_argument(
        "--opset",
        type=int,
        default=14,
        help="ONNX opset version (default: 14)"
    )
    
    args = parser.parse_args()
    
    export_to_onnx(
        checkpoint_path=args.checkpoint,
        output_path=args.output,
        sequence_length=args.sequence_length,
        input_dim=args.input_dim,
        opset_version=args.opset
    )


if __name__ == "__main__":
    main()
